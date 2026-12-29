# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..core import MR_ERRORS, TIMEOUT, AuthError, _fnum, _hex6, _int, _num, _try, log, split_list

MR_SLOW = 30.0
MR_OBJECTS = "print_stats&virtual_sdcard&toolhead&mmu&print_task_config"
MR_STATES = {"standby": "IDLE", "printing": "RUNNING", "paused": "PAUSE", "complete": "FINISH",
             "cancelled": "FAILED", "error": "FAILED"}


def _mr_open(link: dict, path: str, data: bytes | None = None, head: dict | None = None):
    head = dict(head or {}, **({"X-Api-Key": link["code"]} if link.get("code") else {}))
    req = urllib.request.Request(mr_base(link["ip"]) + path, data=data, headers=head,
                                 method="POST" if data is not None else "GET")
    try:
        return urllib.request.urlopen(req, timeout=TIMEOUT, context=_tls())
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise AuthError("Moonraker refused the API key") from exc
        raise


def mr_get(link: dict, path: str) -> dict:
    with _mr_open(link, path) as resp:
        doc = json.loads(resp.read().decode("utf-8"))
    res = doc.get("result") if isinstance(doc, dict) else None
    if not isinstance(res, dict):
        raise ValueError("Not a Moonraker reply")
    return res


def mr_gcode(link: dict, script: str) -> None:
    with _mr_open(link, "/printer/gcode/script?script=" + urllib.parse.quote(script), b"") as resp:
        resp.read()


def _mr_colour(value: object) -> str:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        nums = [_fnum(v) for v in value[:3]]
        if None in nums:
            return ""
        k = 255 if max(nums) <= 1 else 1
        return "".join(f"{max(0, min(255, round(n * k))):02X}" for n in nums)
    return _hex6(value)


def _mr_gates(mmu: dict) -> list[dict]:
    """Happy Hare gates, each with the tools that map to it."""
    def at(key: str, i: int):
        v = mmu.get(key)
        return v[i] if isinstance(v, list) and i < len(v) else None

    ttg = mmu.get("ttg_map") if isinstance(mmu.get("ttg_map"), list) else []
    count = _int(mmu.get("num_gates"), 0) or len(mmu.get("gate_status") or [])
    gates = []
    for i in range(min(count, KLIPPER_SLOTS["mmu"])):
        sid = _int(at("gate_spool_id", i))
        gates.append({"tray_type": str(at("gate_material", i) or "").strip(),
                      "tray_color": _mr_colour(at("gate_color_rgb", i)) or _hex6(at("gate_color", i)),
                      "tray_sub_brands": str(at("gate_filament_name", i) or "").strip(),
                      "spool_id": sid if sid > 0 else None, "empty": _int(at("gate_status", i)) == 0,
                      "tools": [t for t, g in enumerate(ttg) if _int(g) == i] if ttg else [i]})
    return gates


def _mr_tool(name: object) -> int:
    m = re.fullmatch(r"extruder(\d*)", str(name or ""))
    return (int(m.group(1)) if m.group(1) else 0) if m else -1


def mr_apply(pid: str, link: dict, status: dict, extra: dict) -> None:
    ps = status.get("print_stats") if isinstance(status.get("print_stats"), dict) else {}
    vs = status.get("virtual_sdcard") if isinstance(status.get("virtual_sdcard"), dict) else {}
    th = status.get("toolhead") if isinstance(status.get("toolhead"), dict) else {}
    mmu = status.get("mmu") if isinstance(status.get("mmu"), dict) else None
    ptc = status.get("print_task_config") if isinstance(status.get("print_task_config"), dict) else {}
    xmap = ptc.get("extruder_map_table")
    file = str(ps.get("filename") or "")
    pct = max(0, min(100, round((_num(vs.get("progress")) or 0) * 100)))
    info = ps.get("info") if isinstance(ps.get("info"), dict) else {}
    meta = extra.get("meta") or {}
    est, took = _num(meta.get("estimated_time")), _num(ps.get("print_duration")) or 0
    left = est - took if est else (took / (pct / 100) - took if pct >= 1 else None)
    action = str((mmu or {}).get("action") or "")
    # Happy Hare's bypass, gate -2, feeds from a spool beside the MMU.
    at = _int(mmu.get("gate")) if mmu else -1
    hh = str((mmu or {}).get("spoolman_support") or "off").lower()
    net_put(pid, link, MR_STATES.get(str(ps.get("state") or "").lower(), "IDLE"), pct, Path(file).stem, file, left,
            extra.get("job") or "", gates=_mr_gates(mmu) if mmu else None, active=extra.get("spool"),
            books=bool(extra.get("sm") and (extra.get("spool") or hh in ("push", "pull"))),
            layer=info.get("current_layer"), layers=info.get("total_layer"),
            tool=_int((mmu or {}).get("tool")) if mmu else _mr_tool(th.get("extruder")),
            gate=at, stage=action if action and action.lower() != "idle" else None,
            holder={} if mmu else None, src="ext" if at == -2 else "mms" if at >= 0 else None,
            past=extra.get("past"),
            xmap=[_int(h) for h in xmap] if isinstance(xmap, list) and xmap else None)


_no_history: dict = {}


def mr_past(jobs: list) -> dict:
    """{job id: (result, percent, file)} for the printer's ended jobs."""
    out = {}
    for j in jobs:
        if not isinstance(j, dict) or j.get("status") == "in_progress" or not j.get("job_id"):
            continue
        meta = j.get("metadata") if isinstance(j.get("metadata"), dict) else {}
        used, total = _num(j.get("filament_used")) or 0, _num(meta.get("filament_total"))
        done = j.get("status") == "completed"
        result = "finished" if done else "cancelled" if total else "unknown"
        pct = 100 if done else max(0, min(100, round(100 * used / total))) if total else 0
        out[str(j["job_id"])] = (result, pct, str(j.get("filename") or ""))
    return out


def mr_session(pid: str, link: dict, stop: threading.Event) -> None:
    meta: dict = {}
    extra: dict = {}
    key, slow, beat = None, 0.0, time.time()
    mr_get(link, "/server/info")
    log.info("Live link to a Klipper printer connected")
    while _live_active() and not stop.is_set():
        if time.time() - beat > LIVE_AWAY / 2:
            key = None
        beat = time.time()
        status = mr_get(link, "/printer/objects/query?" + MR_OBJECTS).get("status") or {}
        ps = status.get("print_stats") if isinstance(status.get("print_stats"), dict) else {}
        file = str(ps.get("filename") or "")
        if file and file not in meta:
            meta[file] = _try(mr_get, link, "/server/files/metadata?filename=" + urllib.parse.quote(file))
        if (file, ps.get("state")) != key:
            key = (file, ps.get("state"))
            try:
                jobs = mr_get(link, "/server/history/list?limit=25&order=desc").get("jobs") or []
                _no_history.pop(pid, None)
            except (OSError, ValueError):
                # Start the link again and retry, unless this Moonraker just has no history.
                _no_history[pid] = _no_history.get(pid, 0) + 1
                if _no_history[pid] < 3:
                    raise
                jobs = []
            job = jobs[0] if jobs and isinstance(jobs[0], dict) else {}
            extra["job"] = str(job.get("job_id") or "") if file and job.get("filename") == file else ""
            extra["past"] = mr_past(jobs)
        if time.monotonic() - slow > MR_SLOW:
            slow = time.monotonic()
            sm = _try(mr_get, link, "/server/spoolman/status")
            extra["sm"] = bool(sm.get("spoolman_connected"))
            sid = _int(sm.get("spool_id"))
            extra["spool"] = sid if sid > 0 else None
        extra["meta"] = meta.get(file) or {}
        _live["links"][pid] = "live"
        mr_apply(pid, link, status, extra)
        stop.wait(_net_gap(pid))


def mr_items(meta: dict) -> list[dict] | None:
    """Grams per tool from Moonraker's file metadata."""
    weights = meta.get("filament_weights")
    if not isinstance(weights, list):
        weights = []
    colours = meta.get("filament_colors")
    colours = colours if isinstance(colours, list) else split_list(colours)
    return _rows(weights, colours, split_list(meta.get("filament_type")))


def mr_fetch_job(link: dict, job: dict) -> list[dict] | None:
    file = job.get("file") or ""
    if not file:
        return None
    meta = mr_get(link, "/server/files/metadata?filename=" + urllib.parse.quote(file))
    items = mr_items(meta)
    if items:
        return items
    # Older Moonraker (such as on the Snapmaker U1) gives only a total, so read the grams per tool from the G-code.
    with _mr_open(link, "/server/files/gcodes/" + urllib.parse.quote(file), head={"Range": f"bytes=-{GCODE_TAIL}"}) as resp:
        items = net_items(gcode_meta(resp))
    total = _num(meta.get("filament_weight_total"))
    if items or not total or len(split_list(meta.get("filament_type"))) > 1:
        return items
    return mr_items(dict(meta, filament_weights=[total]))


def _mr_loaded(state: dict) -> list[dict]:
    """The trays in tool order, then the external spool holder beside a CFS, MMU or material station."""
    trays, holder = _mr_slots(state), state.get("holder")
    if holder is None:
        return trays
    cfg = printer_by_id(state.get("link")) or {}
    sid = next((u["slots"][0] for u in cfg.get("units", []) if u["kind"] == "ext"), None)
    if cfg.get("no_ext"):
        sid = None
    return trays + [dict(holder, key=254, ext=True, spare=True, at="External Spool",
                         spool_id=_int(sid) if sid else None)]


def _mr_slots(state: dict) -> list[dict]:
    """Happy Hare gates, else the CFS, MMU or toolheads set up by hand."""
    cfg = printer_by_id(state.get("link"))
    units = {u["kind"]: u["slots"] for u in (cfg or {}).get("units", [])}
    if state.get("gates"):
        return [dict(g, key=i) for i, g in enumerate(state["gates"])]
    if cfs(cfg or {}):
        # CFS slots: the printer says what is loaded, the spool comes from the slot's assignment.
        rep = state.get("cfs") or []
        return [dict({k: v for k, v in (rep[i] if i < len(rep) else {}).items() if k != "on"},
                     key=i, cfs=i, spool_id=_int(s) if s else None) for i, s in enumerate(units["mmu"])]
    if (cfg or {}).get("type") == "flashforge":
        # Each toolhead has its own spool; the printer says what it holds and which head prints.
        rep = state.get("cfs") or []
        return [dict({k: v for k, v in (rep[i] if i < len(rep) else {}).items() if k != "on"},
                     key=i, ff=i, at=f"T{i}", spool_id=_int(s) if s else None)
                for i, s in enumerate(units.get("tool") or [None])]
    if "mmu" in units:
        return [{"key": i, "spool_id": _int(s) if s else None, "tools": [i]} for i, s in enumerate(units["mmu"])]
    heads = units.get("tool") or [None]
    act = state.get("active")
    # Snapmaker U1: filament n prints from the head in extruder_map_table[n - 1].
    xmap = state.get("xmap")
    return [{"key": 100 + i, "head": True, "tools": [t for t, h in enumerate(xmap) if h == i] if xmap else [i],
             "spool_id": _int(s) if s else (act if len(heads) == 1 else None)} for i, s in enumerate(heads)]


def mr_test(host: str, code: str, user: str = "") -> dict:
    link = {"ip": host, "code": code}
    try:
        info = mr_get(link, "/server/info")
    except AuthError:
        return {"ok": False, "text": "Moonraker refused the API key"}
    except MR_ERRORS as exc:
        return {"ok": False, "text": f"Can't reach Moonraker at {mr_base(host)} ({exc})"}
    parts = [f"Moonraker {info.get('moonraker_version') or ''}".strip()]
    klipper = _try(mr_get, link, "/printer/info").get("software_version")
    if klipper:
        parts.append(f"Klipper {str(klipper).split('-')[0]}")
    objs = _try(mr_get, link, "/printer/objects/list").get("objects") or []
    heads = len([o for o in objs if re.fullmatch(r"extruder\d*", str(o))])
    parts.append(f"{heads} Toolheads" if heads > 1 else "1 Toolhead")
    if "mmu" in objs:
        gates = _mr_gates((_try(mr_get, link, "/printer/objects/query?mmu").get("status") or {}).get("mmu") or {})
        parts.append(f"Happy Hare, {len(gates)} Gates")
    sm = _try(mr_get, link, "/server/spoolman/status")
    return {"ok": True, "text": " · ".join(parts), "books": bool(sm.get("spoolman_connected"))}


from ..printers import KLIPPER_SLOTS, cfs, printer_by_id
from .common import (
    GCODE_TAIL,
    LIVE_AWAY,
    _live,
    _live_active,
    _net_gap,
    _rows,
    _tls,
    gcode_meta,
    mr_base,
    net_items,
    net_put,
)
