# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import re
import threading
import time

from ..core import AuthError, log, source


def _local_run(pid: str, link: dict, stop: threading.Event) -> None:
    fails, worked = 0, False
    while _live_active() and not stop.is_set():
        _live["links"][pid] = "connecting"
        start = time.monotonic()
        with _live_lock:
            if pid in _live["printers"]:
                _live["printers"][pid]["fresh"] = True
                # A new connection is told the printer's state afresh.
                _live["printers"][pid].pop("resume", None)
        try:
            NET_SESSIONS.get(link.get("type"), _local_session)(pid, link, stop)
        except AuthError:
            # A code that has worked may be refused while the printer restarts.
            worked = worked or _live["links"].get(pid) == "live"
            _live["links"][pid] = "auth"
            log.warning("A printer refused the access code or API key")
            if not worked:
                return
            stop.wait(LIVE_AUTH)
        except TopicError:
            _live["links"][pid] = "serial"
            log.warning("A printer refused the status topic")
            return
        except Exception as exc:
            worked = worked or _live["links"].get(pid) == "live"
            fails = 0 if time.monotonic() - start > LIVE_DEAD else fails + 1
            _live["links"][pid] = "unreachable" if fails else "connecting"
            log.warning("Live link to a printer stopped: %s", exc)
            stop.wait(LIVE_RETRY[min(fails, len(LIVE_RETRY) - 1)])
    _live["links"].pop(pid, None)


_sync_lock = threading.RLock()


def _local_sync() -> bool:
    """Match the local connections to the saved printers."""
    with _sync_lock:
        codes = read_codes()
        wanted = {}
        for printer in printers_cfg():
            code = codes.get(_code_key(printer["id"]), "")
            if printer.get("ip") and (code or printer["type"] in KEYLESS):
                wanted[printer["id"]] = {"ip": printer["ip"], "serial": printer["serial"], "code": code,
                                         "name": printer["name"], "type": printer["type"], "user": printer["user"]}
        for pid in list(_local):
            entry = _local[pid]
            if wanted.get(pid) != entry["link"]:
                entry["stop"].set()
                del _local[pid]
                _live["links"].pop(pid, None)
                with _live_lock:
                    _live["printers"].pop(pid, None)
        # Set before the threads start, as each one stops at once when nothing keeps it.
        _live["keep"] = bool(wanted) and tracking() and source() == "spoolman"
        for pid, link in wanted.items():
            entry = _local.get(pid)
            if entry and (entry["thread"].is_alive() or _live["links"].get(pid) in ("auth", "serial")):
                continue
            stop = threading.Event()
            thread = threading.Thread(target=_local_run, args=(pid, link, stop), daemon=True)
            _local[pid] = {"link": link, "stop": stop, "thread": thread}
            thread.start()
        return bool(wanted)


def live_poll() -> dict:
    """Keep live links alive while the Printer tab is open; never blocks."""
    _live["seen"] = time.monotonic()
    _local_sync()
    return live_snapshot()


def printer_test(data: dict) -> dict:
    pid = str(data.get("id") or "")[:32]
    code = re.sub(r"\s", "", str(data.get("code") or ""))[:64] or read_codes().get(_code_key(pid), "")
    host = str(data.get("host") or "").strip()[:64]
    if not re.fullmatch(r"(https?://)?[A-Za-z0-9.\-]+(:\d{1,5})?", host):
        return {"type": "printer_test", "id": pid, "ok": False, "text": "Enter the printer's address, such as voron.local"}
    kind = data.get("kind") if data.get("kind") in NET else "klipper"
    user = str(data.get("user") or "").strip()[:32]
    if kind == "flashforge":
        user = re.sub(r"[^A-Za-z0-9]", "", str(data.get("serial") or ""))[:32] or (printer_by_id(pid) or {}).get("serial", "")
    return {"type": "printer_test", "id": pid, **NET_TESTS[kind](host, code, user)}


from ..printers import KEYLESS, NET, printer_by_id, printers_cfg
from ..usage import tracking
from .bambu import _code_key, _local_session, live_snapshot, read_codes
from .common import (
    LIVE_AUTH,
    LIVE_DEAD,
    LIVE_RETRY,
    TopicError,
    _live,
    _live_active,
    _live_lock,
    _local,
)
from .creality import cr_session, cr_test
from .flashforge import ff_session, ff_test
from .moonraker import mr_session, mr_test
from .octoprint import op_session, op_test
from .prusalink import pl_session, pl_test

NET_SESSIONS = {"klipper": mr_session, "prusalink": pl_session, "octoprint": op_session, "creality": cr_session,
                "flashforge": ff_session}
NET_TESTS = {"klipper": mr_test, "prusalink": pl_test, "octoprint": op_test, "creality": cr_test, "flashforge": ff_test}
