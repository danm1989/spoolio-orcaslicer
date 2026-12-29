# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.request

from ..core import TIMEOUT, AuthError, _hex6, _num, clean_url, split_list

LIVE_IDLE = 90.0
LIVE_PING = 15.0
LIVE_DEAD = 35.0
LIVE_JUMP = 10.0
LIVE_RETRY = (2.0, 5.0, 15.0)
# A printer unheard from this long may have finished, cleared or started a print.
LIVE_AWAY = 60.0
LIVE_AUTH = 60.0
_live: dict = {"seen": 0.0, "printers": {}, "links": {}, "keep": False}
_local: dict = {}
_live_lock = threading.Lock()


class TopicError(Exception):
    pass


def _live_active() -> bool:
    return time.monotonic() - _live["seen"] < LIVE_IDLE or _live["keep"]


def _cert_serial(sock) -> str:
    """Serial from the printer certificate's subject CN."""
    found = ""
    for part in (sock.getpeercert(binary_form=True) or b"").split(b"\x06\x03\x55\x04\x03")[1:]:
        if len(part) > 2 and part[1] < 128:
            val = part[2:2 + part[1]].decode("ascii", "ignore")
            if re.fullmatch(r"[A-Za-z0-9]{8,32}", val):
                found = val
    return found


_tls_ctx: list = []


def _tls() -> ssl.SSLContext:
    # Built once; printers use self-signed certificates, so nothing is verified.
    if not _tls_ctx:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        _tls_ctx.append(ctx)
    return _tls_ctx[0]


NET_POLL = 3.0
NET_IDLE = 15.0


def mr_base(host: str) -> str:
    host = clean_url(host)
    return host if re.match(r"https?://", host) else "http://" + host


def net_put(pid: str, link: dict, gs: str, pct: int, name: str, file: str, left: float | None, job: str,
            gates: list | None = None, active: int | None = None, books: bool = False, layer=None, layers=None,
            tool: int = -1, gate: int = -1, stage: str | None = None, xmap: list | None = None,
            cfs: list | None = None, past: dict | None = None, holder: dict | None = None,
            src: str | None = None) -> None:
    """Merge one status from a non-Bambu printer into the live state."""
    with _live_lock:
        state = _live["printers"].setdefault(pid, {"name": link["name"], "units": {}, "ext": {}, "time": 0.0,
                                                  "link": pid, "kind": "net"})
        state.update(time=time.time(), gates=gates, active=active, books=books, xmap=xmap, cfs=cfs,
                     past=past or {}, holder=holder)
        prog = state.setdefault("prog", {})
        was = prog.get("gcode_state")
        if gs != was:
            state["changed"] = time.monotonic()
        prog.update(gcode_state=gs, mc_percent=pct, layer_num=layer, total_layer_num=layers, subtask_name=name,
                    gcode_file=file, mc_remaining_time=round(max(0.0, left) / 60) if left is not None else None,
                    tool=tool, gate=gate, stage=stage, src=src if holder is not None else None)
        if gs in ("FINISH", "FAILED"):
            if was in LIVE_STATES:
                prog["end"] = time.time()
        else:
            prog.pop("end", None)
        state.setdefault("job", {}).update(gcode_state=gs, mc_percent=pct, subtask_name=name, gcode_file=file,
                                           task_id=job)
        events = usage_track(pid, state, True)
    for event in events:
        usage_event(*event)


def _net_gap(pid: str) -> float:
    # Fast while printing, just after a change, or while the Printer tab is open.
    now = time.monotonic()
    with _live_lock:
        st = _live["printers"].get(pid) or {}
        busy = (st.get("prog") or {}).get("gcode_state") in LIVE_STATES or now - st.get("changed", 0.0) < 60
    return NET_POLL if busy or now - _live["seen"] < 10 else NET_IDLE


def _rows(weights: list, colours: list, types: list) -> list[dict] | None:
    rows = []
    for i, grams in enumerate(weights):
        grams = _num(grams) or 0.0
        if grams > 0:
            rows.append({"n": i + 1, "grams": round(grams, 2), "preset": "",
                         "colour": _hex6(colours[i]) if i < len(colours) else "",
                         "material": str(types[i]) if i < len(types) else ""})
    return rows or None


GCODE_TAIL = 262144


_openers: list = []


def net_open(link: dict, path: str, head: dict | None = None):
    """One GET to PrusaLink or OctoPrint; digest sign-in when a user is set, else the API key."""
    url = mr_base(link["ip"]) + path
    head = dict(head or {})
    if link.get("user"):
        mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        mgr.add_password(None, url, link["user"], link.get("code") or "")
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_tls()),
                                             urllib.request.HTTPDigestAuthHandler(mgr))
    else:
        if link.get("code"):
            head["X-Api-Key"] = link["code"]
        if not _openers:
            _openers.append(urllib.request.build_opener(urllib.request.HTTPSHandler(context=_tls())))
        opener = _openers[0]
    try:
        return opener.open(urllib.request.Request(url, headers=head), timeout=TIMEOUT)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise AuthError("The printer refused the password or API key") from exc
        raise


def net_get(link: dict, path: str) -> dict:
    with net_open(link, path) as resp:
        body = resp.read()
    doc = json.loads(body.decode("utf-8")) if body.strip() else {}
    if not isinstance(doc, dict):
        raise ValueError("Not a JSON reply")
    return doc


def _heads(pid: str) -> int:
    cfg = printer_by_id(pid)
    return next((len(u["slots"]) for u in (cfg or {}).get("units", []) if u["kind"] == "tool"), 1)


def net_items(meta: dict) -> list[dict] | None:
    """Grams per tool from slicer metadata, as PrusaLink or the G-code itself gives it."""
    weights = meta.get("filament used [g] per tool")
    if not isinstance(weights, list):
        weights = [float(v) for v in re.findall(r"[\d.]+", str(meta.get("filament used [g]") or ""))]
    types = meta.get("filament_type per tool")
    types = types if isinstance(types, list) else split_list(meta.get("filament_type"))
    return _rows(weights, split_list(meta.get("filament_colour") or meta.get("extruder_colour")), types)


def gcode_meta(resp) -> dict:
    """The slicer's ``; key = value`` notes from the last part of a G-code download."""
    tail = b""
    while chunk := resp.read(65536):
        tail = (tail + chunk)[-GCODE_TAIL:]
    meta: dict = {}
    for m in re.finditer(r"^;\s*([a-z_ ]+(?:\[g\])?)\s*=\s*(.*)$", tail.decode("utf-8", "replace"), re.M):
        meta.setdefault(m.group(1).strip(), m.group(2).strip())
    return meta


LIVE_STATES = ("PREPARE", "RUNNING", "PAUSE")


from ..printers import printer_by_id
from ..usage import usage_event, usage_track
