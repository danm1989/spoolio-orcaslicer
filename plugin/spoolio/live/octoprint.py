# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import threading
import time
import urllib.parse
from pathlib import Path

from ..core import MR_ERRORS, AuthError, _num, _try, log

OP_STATES = {"printing": "RUNNING", "printing from sd": "RUNNING", "starting": "RUNNING", "resuming": "RUNNING",
             "pausing": "PAUSE", "paused": "PAUSE", "finishing": "RUNNING", "cancelling": "FAILED"}


def op_session(pid: str, link: dict, stop: threading.Event) -> None:
    """Poll OctoPrint while the live link is wanted."""
    net_get(link, "/api/version")
    log.info("Live link to an OctoPrint printer connected")
    last, job_id, file = "IDLE", "", ""
    while _live_active() and not stop.is_set():
        doc = net_get(link, "/api/job")
        jb = doc.get("job") if isinstance(doc.get("job"), dict) else {}
        pg = doc.get("progress") if isinstance(doc.get("progress"), dict) else {}
        f = jb.get("file") if isinstance(jb.get("file"), dict) else {}
        pct = max(0, min(100, int(_num(pg.get("completion")) or 0)))
        gs = OP_STATES.get(str(doc.get("state") or "").lower())
        if gs is None:
            gs = last if last in ("FINISH", "FAILED", "IDLE") else "FINISH" if pct >= 100 else "FAILED"
        if gs == "RUNNING" and last not in ("RUNNING", "PAUSE"):
            file = str(f.get("path") or f.get("name") or "")
            job_id = f"{file}@{int(time.time() - (_num(pg.get('printTime')) or 0)) // 60}"
        last = gs
        _live["links"][pid] = "live"
        net_put(pid, link, gs, pct, Path(file).stem, file, _num(pg.get("printTimeLeft")), job_id,
                tool=0 if _heads(pid) == 1 else -1)
        stop.wait(_net_gap(pid))


def op_fetch_job(link: dict, job: dict) -> list[dict] | None:
    """Grams per tool from the slicer's notes at the end of the G-code."""
    file = job.get("file") or ""
    if not file:
        return None
    with net_open(link, "/downloads/files/local/" + urllib.parse.quote(file), {"Range": f"bytes=-{GCODE_TAIL}"}) as resp:
        return net_items(gcode_meta(resp))


def op_test(host: str, code: str, user: str = "") -> dict:
    link = {"ip": host, "code": code}
    if not code:
        return {"ok": False, "text": "Enter an OctoPrint API key"}
    try:
        ver = net_get(link, "/api/version")
        net_get(link, "/api/job")
    except AuthError:
        return {"ok": False, "text": "OctoPrint refused the API key"}
    except MR_ERRORS as exc:
        return {"ok": False, "text": f"Can't reach OctoPrint at {mr_base(host)} ({exc})"}
    plugins = (_try(net_get, link, "/plugin/pluginmanager/plugins").get("plugins") or [])
    books = any("spool" in str(x.get("key") or "").lower() and x.get("enabled") for x in plugins if isinstance(x, dict))
    return {"ok": True, "text": f"OctoPrint {ver.get('server') or ''}".strip(), "books": books}


# Imported last, as these modules import this one too.
from .common import (
    GCODE_TAIL,
    _heads,
    _live,
    _live_active,
    _net_gap,
    gcode_meta,
    mr_base,
    net_get,
    net_items,
    net_open,
    net_put,
)
