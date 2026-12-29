# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import re
import threading
import urllib.request

from ..core import MR_ERRORS, TIMEOUT, AuthError, _fnum, _hex6, log

FF_PORT = 8898
FF_PAUSE = ("paused", "pausing", "pause")
FF_PREP = ("heating", "busy", "calibrate_doing")
FF_STOP = ("cancel", "canceled", "cancelled", "cancelling", "canceling", "stopped")


def ff_post(link: dict, path: str) -> dict:
    """One call to the printer's own LAN API; the serial number and check code go in the body."""
    host = re.sub(r"^\w+://", "", link["ip"].strip()).split("/")[0]
    if not re.search(r":\d+$", host):
        host += f":{FF_PORT}"
    body = json.dumps({"serialNumber": link.get("serial") or "", "checkCode": link.get("code") or ""}).encode()
    req = urllib.request.Request(f"http://{host}/{path}", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read()
    doc = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else {}
    if not isinstance(doc, dict):
        raise ValueError("Not a JSON reply")
    code = _fnum(doc.get("code"))
    if code in (1, -1):
        raise AuthError("The printer refused the serial number or check code")
    if code not in (0, 200, None):
        raise ValueError(str(doc.get("message") or f"Error {code}")[:200])
    return doc.get("detail") if isinstance(doc.get("detail"), dict) else {}


def ff_slots(d: dict, on: int = -1) -> list[dict]:
    """What the printer says each toolhead holds, in toolhead order."""
    st = d.get("matlStationInfo") if isinstance(d.get("matlStationInfo"), dict) else {}
    infos = [s for s in st.get("slotInfos") or [] if isinstance(s, dict)]
    slots = []
    for i, s in enumerate(sorted(infos, key=lambda s: _fnum(s.get("slotId")) or 0)):
        kind = str(s.get("materialName") or "").strip()
        col = _hex6(s.get("materialColor"))
        full = s.get("hasFilament") is not False and bool(kind or col)
        slots.append({"tray_type": kind if full else "", "tray_color": col if full else "",
                      "tray_sub_brands": kind if full else "", "empty": not full, "on": i == on})
    return slots


def ff_holder(d: dict) -> dict | None:
    """The spool holder beside a material station. A tool changer's holders are its toolheads."""
    info = d.get("indepMatlInfo")
    if not (isinstance(info, dict) and d.get("hasMatlStation") and _fnum(d.get("nozzleCnt")) == 1 and ff_slots(d)):
        return None
    kind = str(info.get("materialName") or "").strip()
    return {"tray_type": kind, "tray_color": _hex6(info.get("materialColor")), "tray_sub_brands": kind}


def ff_head(d: dict, live: bool) -> int:
    """The toolhead printing now: the slot the printer names, else the one nozzle being heated."""
    st = d.get("matlStationInfo") if isinstance(d.get("matlStationInfo"), dict) else {}
    slot = int(_fnum(st.get("currentSlot")) or 0)
    if slot > 0:
        return slot - 1
    hot = [i for i, t in enumerate(d.get("nozzleTargetTemps") or []) if (_fnum(t) or 0) > 0]
    return hot[0] if live and len(hot) == 1 else -1


def ff_state(d: dict, last: str) -> str:
    st = str(d.get("status") or "").strip().lower()
    if st == "printing":
        # It says printing while it heats up too, before the first layer.
        return "RUNNING" if (_fnum(d.get("printLayer")) or 0) >= 1 or (_fnum(d.get("printProgress")) or 0) > 0 else "PREPARE"
    if st in FF_PAUSE:
        return "PAUSE"
    if st in FF_PREP:
        return last if last in LIVE_STATES else "IDLE" if last else ""
    if st == "completed":
        return "FINISH"
    if st in FF_STOP:
        return "FAILED"
    if st == "error":
        # A filament run-out can be fixed and the print resumed.
        return "PAUSE" if last in LIVE_STATES else last if last in ("FINISH", "FAILED", "IDLE") else ""
    # Back to ready with no "completed" in between means it was stopped.
    return "FAILED" if last in LIVE_STATES else last if last in ("FINISH", "FAILED") else "IDLE"


def ff_name(file: str) -> str:
    return re.sub(r"(\.gcode)?(\.3mf)?$", "", file.rsplit("/", 1)[-1], flags=re.I)


def ff_apply(pid: str, link: dict, d: dict, run: dict) -> None:
    gs = ff_state(d, run.get("gs", ""))
    if not gs:
        # Just connected to a printer that could be mid-print: wait until it says.
        return
    run["gs"] = gs
    live = gs in LIVE_STATES
    file = str(d.get("printFileName") or "") if gs != "IDLE" else ""
    pct = _fnum(d.get("printProgress")) or 0
    pct = 100 if gs == "FINISH" else max(0, min(100, round(pct * 100 if pct <= 1 else pct)))
    head, holder, src = ff_head(d, live), ff_holder(d), None
    if holder is not None:
        # No station slot in use means the print feeds from outside it.
        slot = int(_fnum((d.get("matlStationInfo") or {}).get("currentSlot")) or 0)
        head, src = slot - 1, "mms" if slot > 0 else "ext"
    layer, layers = (_fnum(d.get("printLayer")), _fnum(d.get("targetPrintLayer"))) if gs != "IDLE" else (None, None)
    # No job id: the printer has none, so a print is known by its file.
    net_put(pid, link, gs, pct, ff_name(file), file, _fnum(d.get("estimatedTime")) if live else None, "",
            layer=int(layer) if layer else None, layers=int(layers) if layers else None,
            tool=head, cfs=ff_slots(d, head), holder=holder, src=src)


def ff_session(pid: str, link: dict, stop: threading.Event) -> None:
    d = ff_post(link, "detail")
    log.info("Live link to a Flashforge printer connected")
    run: dict = {}
    while _live_active() and not stop.is_set():
        _live["links"][pid] = "live"
        ff_apply(pid, link, d, run)
        stop.wait(_net_gap(pid))
        if stop.is_set():
            break
        d = ff_post(link, "detail")


def ff_fetch_job(link: dict, job: dict) -> list[dict] | None:
    # The printer reports no grams and won't hand back the file, so the slice is used instead.
    return None


def ff_test(host: str, code: str, serial: str = "") -> dict:
    if not serial:
        return {"ok": False, "text": "Enter the printer's serial number"}
    if not code:
        return {"ok": False, "text": "Enter the printer's check code"}
    try:
        d = ff_post({"ip": host, "serial": serial, "code": code}, "detail")
    except AuthError:
        return {"ok": False, "text": "The printer refused the serial number or check code"}
    except MR_ERRORS as exc:
        return {"ok": False, "text": f"Can't reach a Flashforge printer at {host} on port {FF_PORT} ({exc})"}
    if not d:
        return {"ok": False, "text": "The printer didn't send its details"}
    heads = int(_fnum(d.get("nozzleCnt")) or 0) or len(ff_slots(d)) or 1
    parts = [str(d.get("model") or d.get("name") or "Flashforge printer").strip(),
             f"Firmware {d['firmwareVersion']}" if d.get("firmwareVersion") else "",
             f"{heads} Toolheads" if heads > 1 else "1 Toolhead"]
    return {"ok": True, "text": " · ".join(x for x in parts if x), "heads": heads}


from .common import LIVE_STATES, _live, _live_active, _net_gap, net_put
