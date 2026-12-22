# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import threading
import urllib.parse
from pathlib import Path

from ..core import MR_ERRORS, AuthError, _num, _try, log

PL_STATES = {"PRINTING": "RUNNING", "PAUSED": "PAUSE", "ATTENTION": "PAUSE", "FINISHED": "FINISH",
             "STOPPED": "FAILED", "ERROR": "FAILED"}


def pl_session(pid: str, link: dict, stop: threading.Event) -> None:
    """Poll PrusaLink while the live link is wanted."""
    net_get(link, "/api/version")
    log.info("Live link to a PrusaLink printer connected")
    job: dict = {}
    while _live_active() and not stop.is_set():
        st = net_get(link, "/api/v1/status")
        pr = st.get("printer") if isinstance(st.get("printer"), dict) else {}
        jb = st.get("job") if isinstance(st.get("job"), dict) else {}
        jid = str(jb.get("id") or "")
        if jid and str(job.get("id") or "") != jid:
            job = _try(net_get, link, "/api/v1/job")
        f = job.get("file") if isinstance(job.get("file"), dict) else {}
        file = (str(f.get("path") or "").rstrip("/") + "/" + str(f.get("name") or "")) if f.get("name") else ""
        gs = PL_STATES.get(str(pr.get("state") or "").upper(), "IDLE")
        pct = max(0, min(100, round(_num(jb.get("progress")) or 0)))
        _live["links"][pid] = "live"
        net_put(pid, link, gs, pct, Path(str(f.get("display_name") or f.get("name") or "")).stem, file,
                _num(jb.get("time_remaining")), str(job.get("id") or ""), tool=0 if _heads(pid) == 1 else -1)
        stop.wait(_net_gap(pid))


def pl_fetch_job(link: dict, job: dict) -> list[dict] | None:
    file = job.get("file") or ""
    if not file:
        return None
    cur = _try(net_get, link, "/api/v1/job")
    f = cur.get("file") if isinstance(cur.get("file"), dict) else {}
    meta = f.get("meta") if f.get("name") and file.endswith("/" + str(f["name"])) else None
    if not isinstance(meta, dict) or "filament used [g] per tool" not in meta:
        meta = net_get(link, "/api/v1/files" + urllib.parse.quote(file)).get("meta") or {}
    return net_items(meta)


def pl_test(host: str, code: str, user: str = "") -> dict:
    link = {"ip": host, "code": code, "user": user or "maker"}
    try:
        ver = net_get(link, "/api/version")
    except AuthError:
        return {"ok": False, "text": "PrusaLink refused the username or password"}
    except MR_ERRORS as exc:
        return {"ok": False, "text": f"Can't reach PrusaLink at {mr_base(host)} ({exc})"}
    info = _try(net_get, link, "/api/v1/info")
    parts = [str(ver.get("text") or "PrusaLink"), str(info.get("name") or info.get("hostname") or "")]
    if info.get("mmu"):
        parts.append("MMU")
    return {"ok": True, "text": " · ".join(x for x in parts if x)}


# Imported last, as these modules import this one too.
from .common import _heads, _live, _live_active, _net_gap, mr_base, net_get, net_items, net_put
