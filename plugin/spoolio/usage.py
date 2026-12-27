# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import re
import threading
import time
from pathlib import Path

from .core import (
    COLOUR_TOLERANCE,
    DATA_DIR,
    _bg,
    _hex6,
    _int,
    _load,
    _num_or,
    _read,
    _read_c,
    _save,
    _spool_cache,
    cfg,
    cfg_edit,
    is_cal,
    log,
    source,
)

USAGE_FILE = DATA_DIR / "usage.json"
USAGE_MODES = ("ask", "auto", "off")
USAGE_PRINTS = 5
_usage: dict = {"plan": None}
_usage_lock = threading.RLock()


def usage_mode() -> str:
    value = cfg().get("book_usage")
    return value if value in USAGE_MODES else "ask"


def stats_only() -> bool:
    return usage_mode() == "off" and cfg().get("stats_when_off") is True


def tracking() -> bool:
    return usage_mode() != "off" or stats_only()


def usage_load(rd=_read) -> dict:
    data = _load(USAGE_FILE, {}, rd)
    data = data if isinstance(data, dict) else {}
    if "prints" not in data and isinstance(data.get("pending"), list):
        data["prints"] = [dict(e, state="pending") for e in data["pending"] if isinstance(e, dict)][:USAGE_PRINTS]
    return {key: data.get(key) if isinstance(data.get(key), kind) else kind()
            for key, kind in (("prints", list), ("active", dict), ("last", dict), ("done", list))}


def usage_save(data: dict) -> None:
    _save(USAGE_FILE, data)


def usage_state() -> dict:
    enabled = source() == "spoolman"
    data = usage_load(_read_c)
    return {"enabled": enabled, "mode": usage_mode(), "stats": cfg().get("stats_when_off") is True,
            "prints": data["prints"] if enabled else []}


def usage_plan(slots: list[dict], gcode: str = "") -> None:
    """Store the latest slice plan for booking the print that follows."""
    if source() != "spoolman":
        return
    used = [{key: slot[key] for key in ("n", "grams", "preset", "colour", "material")}
            for slot in slots if slot["grams"] > 0]
    _usage["plan"] = plan = {"slots": used, "time": time.time()} if used else None
    if plan and gcode:
        # Read now, as OrcaSlicer may replace the file; parsed off the slicing thread.
        try:
            data = Path(gcode).read_bytes()
        except OSError as exc:
            log.info("Could not read the sliced G-code for waste: %s", exc)
        else:
            _bg(_plan_waste, plan, data)
    _local_sync()


def _plan_waste(plan: dict, data: bytes) -> None:
    """Support and purge share of each sliced filament, for printers whose job file can't be read back."""
    waste = parse_waste(data.splitlines())
    for slot in plan["slots"]:
        if slot["n"] in waste:
            slot["ws"], slot["wp"] = waste[slot["n"]]
    log.info("Waste from the slice: %s", {n: waste[n] for n in sorted(waste)})


def match_spool(tray: dict | None, spools: list[dict]) -> dict | None:
    """The spool set on the tray, else the one spool whose RFID tag matches it."""
    if not tray:
        return None
    if "tools" in tray or "cfs" in tray or "ff" in tray or tray.get("spool_id"):
        found = [sp for sp in spools if not sp.get("archived") and _int(sp.get("id")) == tray.get("spool_id")]
        return found[0] if found else None
    uids = _tag_ids([tray.get("tag_uid"), tray.get("tray_uuid")])
    found = [sp for sp in spools if not sp.get("archived") and uids & spool_tags(sp)]
    return found[0] if len(found) == 1 else None


def _loaded(state: dict) -> list[dict]:
    """Trays in slicer slot order, each with its printer tray number as key."""
    if state.get("kind") == "net":
        return _mr_loaded(state)
    p = printer_by_id(state.get("link"))
    saved: dict = {}
    for u in p["units"] if p else []:
        saved.setdefault(u["kind"], []).append(u["slots"])

    def tray(t: dict, kind: str, r: int, i: int, **kw) -> dict:
        # A tray without an RFID tag takes the spool saved in the same slot of the Printer tab.
        us = saved.get(kind) or []
        sid = us[r][i] if r < len(us) and i < len(us[r]) else None
        tag = _tag_ids([t.get("tag_uid"), t.get("tray_uuid")])
        return dict(t, **kw, **({"spool_id": _int(sid)} if sid and not tag and t.get("tray_type") else {}))

    us = state["units"]
    ams, hts = sorted(u for u in us if u < 128), sorted(u for u in us if u >= 128)
    trays = [tray(us[u].get(i, {}), "ams", r, i, key=u * 4 + i, at=f"AMS {r + 1} Slot {i + 1}")
             for r, u in enumerate(ams) for i in range(4)]
    trays += [tray(us[u].get(0, {}), "ht", r, 0, key=u, at=f"AMS HT {r + 1}" if len(hts) > 1 else "AMS HT")
              for r, u in enumerate(hts)]
    if state["ext"]:
        trays.append(tray(state["ext"], "ext", 0, 0, key=254, spare=bool(trays), at="External Spool"))
    return trays


def _note_tray(dev_id: str, state: dict) -> list[tuple]:
    """Remember each tray that feeds the running print. Holds _live_lock."""
    run, p = state.get("run"), state.get("prog") or {}
    t = tray_key(p)
    if not run or not 0 <= t <= 254 or str(p.get("gcode_state") or "").upper() != "RUNNING":
        return []
    if _int(p.get("layer_num"), 0) < 1 or t in run.setdefault("used", []):
        return []
    run["used"].append(t)
    if t not in [tr.get("key") for tr in run["trays"]]:
        run["trays"] = _loaded(state)
    log.info("Print is using printer tray %d", t)
    return [("save", dev_id, dict(run))]


def _fits(item: dict, tray: dict) -> bool:
    if not _same_mat(item.get("material"), tray.get("tray_type")):
        return False
    gap = colour_diff(item.get("colour") or "", _hex6(tray.get("tray_color")))
    return gap is None or gap <= COLOUR_TOLERANCE


def run_tray(run: dict, item: dict, count: int) -> dict | None:
    """The tray a filament slot printed from: the trays seen feeding the print come first."""
    trays = run.get("trays") or []
    if any("cfs" in tr for tr in trays):
        # The CFS says what each slot holds, so a filament goes to the one slot that fits it.
        fit = [tr for tr in trays if not tr.get("empty") and _fits(item, tr)]
        pos = trays[item["n"] - 1] if 0 < item["n"] <= len(trays) else None
        return fit[0] if len(fit) == 1 else pos if pos is not None and (not fit or pos in fit) else None
    if any("tools" in tr for tr in trays):
        return next((tr for tr in trays if item["n"] - 1 in tr.get("tools", [])), None)
    keyed = {tr["key"]: tr for tr in trays if "key" in tr}
    used = [keyed[k] for k in run.get("used") or [] if k in keyed]
    if count == 1 and len(used) == 1:
        return used[0]
    slots = [tr for tr in trays if not tr.get("spare")]
    pos = slots[item["n"] - 1] if 0 < item["n"] <= len(slots) else None
    pool = used or trays
    fit = [tr for tr in pool if _fits(item, tr)]
    if len(fit) == 1:
        return fit[0]
    if pos is not None and (not used or pos in used) and (not fit or pos in fit):
        return pos
    return None


JOB_KEYS = ("task_id", "subtask_id", "gcode_start_time")
USAGE_DONE = 40


def job_ident(job: dict) -> dict:
    out = {k: str(job.get(k) or "") for k in JOB_KEYS}
    out.update(name=str(job.get("subtask_name") or ""), file=str(job.get("gcode_file") or ""))
    return out


def same_job(a: dict | None, b: dict | None) -> bool:
    """Same print, judged by name and file plus whichever ids both sides know."""
    if not a or not b or (a.get("name"), a.get("file")) != (b.get("name"), b.get("file")):
        return False
    known = [k for k in JOB_KEYS if a.get(k) not in ("", "0") and b.get(k) not in ("", "0")]
    return all(a[k] == b[k] for k in known)


def _ended(run: dict, printer: str, result: str, pct: int) -> dict:
    return {**run, "printer": printer, "result": result, "pct": 100 if result == "finished" else pct}


def usage_track(dev_id: str, state: dict, has_state: bool) -> list[tuple]:
    """Track a printer through a print; returns events to handle outside the lock. Holds _live_lock.

    The run is saved to disk while it lasts, so a dropped link or a restart picks it up again.
    """
    job = state.get("job") or {}
    gcode = job.get("gcode_state")
    if not gcode or source() != "spoolman" or not state.get("link") or not tracking():
        return []
    events: list[tuple] = []
    if not state.get("loaded"):
        state["loaded"] = True
        state["fresh"] = True
        with _usage_lock:
            store = usage_load()
        state["run"] = store["active"].get(dev_id)
        state["last"] = store["last"].get(dev_id)
        if state["run"] and not state["run"].get("file"):
            events.append(("fetch", dev_id, state["run"]))
    fresh = has_state and state.pop("fresh", False)
    pct = max(0, min(100, _int(job.get("mc_percent"), 0)))
    ident = job_ident(job)
    run = state.get("run")
    if fresh and run and not same_job(run["job"], ident):
        # The tracked print ended while the link was down and another one has run since.
        events.append(("end", dev_id, _ended(run, state["name"], "unknown", run["pct"])))
        state["run"] = run = None
    if run is None:
        if fresh and gcode in ("FINISH", "FAILED") and state.get("last") and not same_job(state["last"], ident):
            events.append(("missed", dev_id, {"job": ident, "printer": state["name"],
                                              "result": "finished" if gcode == "FINISH" else "cancelled",
                                              "pct": pct, "link": state["link"]}))
        if gcode in ("IDLE", "FINISH", "FAILED"):
            state["idle_seen"] = True
        elif gcode in ("PREPARE", "RUNNING") and (state.get("idle_seen") or pct <= 2 or fresh):
            new = state.get("idle_seen") or pct <= 2
            plan = _usage["plan"]["slots"] if new and _usage["plan"] else None
            state["run"] = {"id": f"{dev_id}-{int(time.time())}", "plan": plan, "file": None, "job": ident,
                            "name": str(job.get("subtask_name") or job.get("gcode_file") or "Print")[:80],
                            "trays": _loaded(state), "pct": 0 if new else pct, "go": not new, "late": not new,
                            "net": state.get("kind") == "net"}
            state["idle_seen"] = False
            events.append(("start", dev_id, dict(state["run"])))
        if not same_job(state.get("last"), ident) and (ident["name"] or ident["file"]):
            state["last"] = ident
            events.append(("last", dev_id, ident))
        return events
    was = go = run.get("go", True)
    if gcode in LIVE_STATES:
        # Progress only counts once the first layer prints; before that the printer may still show the last job's.
        if not go and gcode == "RUNNING" and _int((state.get("prog") or {}).get("layer_num"), 1) >= 1:
            run["go"] = go = True
        step = go != was or go and pct // 5 != run["pct"] // 5 or run["job"] != ident
        if go:
            run["pct"] = max(run["pct"], pct)
            # Flashforge: remember each toolhead seen printing, as Bambu trays are.
            head = _int((state.get("prog") or {}).get("tool"))
            if gcode == "RUNNING" and head >= 0 and any("ff" in t for t in run.get("trays") or []) \
                    and head not in run.setdefault("used", []):
                run["used"].append(head)
                step = True
        run["job"] = ident
        if step:
            events.append(("save", dev_id, dict(run)))
        return events
    if gcode not in ("FINISH", "FAILED", "IDLE"):
        return events
    state["run"] = None
    state["idle_seen"] = True
    state["last"] = ident if ident["name"] or ident["file"] else state.get("last")
    result = "finished" if gcode == "FINISH" else "cancelled"
    events.append(("end", dev_id, _ended(run, state["name"], result, max(run["pct"], pct) if go else 0)))
    return events


def _missed(dev_id: str, info: dict) -> None:
    ident = info["job"]
    run_id = f"{dev_id}-" + re.sub(r"[^A-Za-z0-9]", "", "-".join(ident.values()))[:60]
    with _usage_lock:
        if run_id in usage_load()["done"]:
            return
    items = _try_fetch(dev_id, ident)
    if not items:
        log.info("A print ended while Spoolio was away and its job file couldn't be read")
        return
    with _live_lock:
        state = _live["printers"].get(dev_id)
        trays = _loaded(state) if state else []
    run = {"id": run_id, "plan": None, "file": items, "job": ident, "trays": trays, "late": True,
           "net": bool(state and state.get("kind") == "net"),
           "name": (ident["name"] or ident["file"] or "Print")[:80], "pct": info["pct"]}
    usage_finish(_ended(run, info["printer"], info["result"], info["pct"]), dev_id)


def _end(dev_id: str, run: dict) -> None:
    # Finish first: if Orca closes in between, the saved run is picked up and finished again.
    usage_finish(run, dev_id)

    def drop(d):
        if (d["active"].get(dev_id) or {}).get("id") == run["id"]:
            d["active"].pop(dev_id)
        if run["result"] != "unknown":
            d["last"][dev_id] = run["job"]
    _store(drop)


def usage_event(kind: str, dev_id: str, data: dict) -> None:
    if kind in ("start", "save"):
        _store(lambda d: d["active"].__setitem__(dev_id, data))
    if kind in ("start", "fetch"):
        _bg(_job_fetch, dev_id, data["id"])
    elif kind == "last":
        _store(lambda d: d["last"].__setitem__(dev_id, data))
    elif kind == "end":
        _bg(_end, dev_id, data)
    elif kind == "missed":
        _bg(_missed, dev_id, data)


def _spool_label(spool: dict) -> str:
    filament = spool.get("filament") or {}
    vendor = (filament.get("vendor") or {}).get("name") or ""
    return " ".join(part for part in (vendor, filament.get("name") or f"Spool {spool.get('id')}") if part)


def usage_finish(run: dict, dev_id: str = "") -> None:
    """Work out each slot's spool and grams, then ask or book. Each run is booked once."""
    with _usage_lock:
        if run["id"] in usage_load()["done"]:
            return
    items = run.get("file") or (_try_fetch(dev_id, run["job"]) if dev_id and run.get("job") else None)
    src = "file" if items else "slice"
    items = items or run.get("plan")
    if not items:
        log.info("A print ended but its filament use is unknown")
        return
    url = cfg()["spoolman_url"]
    spools = (plate_spools(url) if url else None) or []
    by_id = {sp.get("id"): sp for sp in spools}
    share = run["pct"] / 100 if run["result"] == "cancelled" else 1.0
    rows = []
    for item in items:
        tray = run_tray(run, item, len(items))
        spool = match_spool(tray, spools)
        grams = round(item["grams"] * share, 1)
        if grams <= 0:
            continue
        ff = bool(tray) and "ff" in tray
        how = "tool" if ff else "cfs" if tray and "cfs" in tray else \
            ("tool" if tray.get("head") else "gate") if tray and "tools" in tray else \
            "pin" if tray and tray.get("spool_id") else "rfid"
        where = tray["at"] if ff else f"CFS {cfs_name(tray['cfs'])}" if how == "cfs" else tray.get("at", "") if how == "pin" else \
            (f"T{item['n'] - 1}" if tray.get("head") else f"Gate {tray['key']}") if how != "rfid" else \
            (f"T{item['n'] - 1}" if run.get("net") else "")
        rows.append({"slot": item["n"], "grams": grams, "preset": item["preset"], "material": item["material"],
                     "colour": item["colour"], "spool": spool["id"] if spool else None,
                     "how": how if spool else "", "label": _spool_label(by_id[spool["id"]]) if spool else "",
                     "state": "open", "error": "", "where": where, **{k: item[k] for k in ("ws", "wp") if k in item}})
    late = bool(run.get("late")) or run["result"] == "unknown"
    with _live_lock:
        books = bool((_live["printers"].get(dev_id) or {}).get("books"))
    entry = {"id": run["id"], "printer": run["printer"], "name": run["name"], "result": run["result"],
             "pct": run["pct"], "time": time.time(), "rows": rows, "late": late, "src": src, "state": "pending",
             "tracked": books and bool(run.get("net")),
             "cal": is_cal(run["name"]) or any(i.get("cal") for i in items)}
    nb = stats_only()
    with _usage_lock:
        data = usage_load()
        if run["id"] in data["done"]:
            return
        data["done"] = [run["id"]] + data["done"][:USAGE_DONE - 1]
        if nb:
            usage_save(data)
            if rows:
                hist_note(dict(entry, nb=True), by_id)
                log.info("A print ended (%s, %d%%): recorded in Stats only", run["result"], run["pct"])
            return
        if rows:
            prints = [entry] + [e for e in data["prints"] if e.get("id") != entry["id"]]
            data["prints"] = prints[:USAGE_PRINTS]
            # Unbooked prints that drop off go to Stats as Not Booked.
            for e in prints[USAGE_PRINTS:]:
                if e.get("state") == "pending" and e.get("rows") and \
                        not any(r.get("state") == "booked" for r in e["rows"]):
                    hist_note(dict(e, nb=True), by_id)
        usage_save(data)
    if not rows:
        log.info("A print ended (%s, %d%%): no filament used, nothing to book", run["result"], run["pct"])
        return
    log.info("A print ended (%s, %d%%, grams from the %s): %d slots to book", run["result"], run["pct"],
             "job file" if src == "file" else "last slice", len(rows))
    if usage_mode() == "auto" and run["result"] == "finished" and not late and not run.get("net"):
        usage_book(entry["id"], None)


def new_spools() -> list[dict]:
    """Bambu RFID spools in a live printer that no Spoolman spool has the tag of."""
    url = cfg().get("spoolman_url", "")
    if source() != "spoolman" or not url or _spool_cache["url"] != url:
        return []
    known = _tag_index()[0]
    skip = set(cfg().get("new_skip") or [])
    out = []
    with _live_lock:
        for dev_id, st in _live["printers"].items():
            if st.get("kind") == "net":
                continue
            trays = [(u, i, t) for u in sorted(st["units"]) for i, t in sorted(st["units"][u].items())]
            if st["ext"]:
                trays.append((254, 0, st["ext"]))
            for unit_id, slot, t in trays:
                ids = _tag_ids(t.get("tray_uuid"))
                if not ids or ids & known or ids & skip or not str(t.get("tray_type") or "").strip():
                    continue
                lo, hi = _int(t.get("nozzle_temp_min"), 0), _int(t.get("nozzle_temp_max"), 0)
                remain = t.get("remain")
                out.append({"uid": sorted(ids)[0], "printer": st["name"], "where": _where(unit_id, slot),
                            "unit": "AMS HT" if 128 <= unit_id < 254 else f"AMS {unit_id + 1}" if unit_id < 128 else "",
                            "name": str(t.get("tray_sub_brands") or t.get("tray_type")).strip(),
                            "m": str(t.get("tray_type")).strip(), "c": _hex6(t.get("tray_color")),
                            "pct": remain if isinstance(remain, (int, float)) and 0 <= remain <= 100 else None,
                            "w": _int(t.get("tray_weight"), 0) or 1000,
                            "dia": _num_or(t.get("tray_diameter"), 1.75) or 1.75,
                            "e": round((lo + hi) / 2) if lo and hi else (hi or None),
                            "b": _int(t.get("bed_temp"), 0) or None})
    return out


_booking: set = set()


def _claim(entry_id: str, ok) -> dict | None:
    # Marked busy so a second click can't book it twice.
    with _usage_lock:
        entry = next((e for e in usage_load()["prints"] if e.get("id") == entry_id), None)
        if entry is None or entry_id in _booking or not ok(entry):
            return None
        _booking.add(entry_id)
        return entry


def _settle(entry_id: str, done: dict, by_id: dict, final) -> None:
    with _usage_lock:
        _booking.discard(entry_id)
        data = usage_load()
        entry = next((e for e in data["prints"] if e.get("id") == entry_id), None)
        if entry is None:
            log.warning("A print left the booking list while Spoolman was being updated")
            return
        for row in entry["rows"]:
            row.update(done.get(row["slot"], {}))
        final(entry)
        usage_save(data)
        hist_note(entry, by_id)


def usage_book(entry_id: str, chosen: list | None, retry: bool = False) -> None:
    """Book the open rows to their spools; chosen holds manual picks. retry resends only failed rows."""
    url = cfg()["spoolman_url"]
    by_id = {sp.get("id"): sp for sp in (plate_spools(url) if url else None) or []}
    entry = _claim(entry_id, lambda e: True)
    if entry is None:
        return
    if retry:
        chosen = [{**r["try"], "slot": r["slot"]} for r in entry["rows"] if r["state"] == "error" and r.get("try")]
    wanted = {}
    for item in chosen if isinstance(chosen, list) else []:
        if isinstance(item, dict):
            wanted[_int(item.get("slot"))] = item
    done = {}
    try:
        for row in entry["rows"]:
            if row["state"] == "booked" or (retry or row["state"] == "skipped") and row["slot"] not in wanted:
                continue
            pick = wanted.get(row["slot"], {})
            spool = _int(pick.get("spool")) if pick.get("spool") not in (None, "") else row["spool"]
            try:
                grams = float(pick["grams"]) if "grams" in pick else row["grams"]
            except (TypeError, ValueError):
                grams = 0.0
            if grams == 0 and "grams" in pick:
                done[row["slot"]] = {"state": "skipped", "error": "", "try": None}
                continue
            if spool in (None, -1) or not 0 < grams <= 5000:
                continue
            try:
                spoolman_use(spool, grams)
            except Exception as exc:
                done[row["slot"]] = {"state": "error", "error": _spoolman_error(exc),
                                     "try": {"spool": spool, "grams": round(grams, 1)}}
                continue
            label = _spool_label(by_id[spool]) if spool in by_id else row.get("label") or f"spool {spool}"
            done[row["slot"]] = {"state": "booked", "error": "", "spool": spool, "grams": round(grams, 1), "label": label,
                                 "try": None}
            log.info("Booked %.1f g to Spoolman spool %s", grams, spool)
    finally:
        _settle(entry_id, done, by_id, lambda e: e.update(state=_book_state(e["rows"])))


def _book_state(rows: list) -> str:
    if any(r["state"] not in ("booked", "skipped") for r in rows):
        return "pending"
    return "booked" if any(r["state"] == "booked" for r in rows) else "skipped"


def usage_skip(entry_id: str, back: bool = False) -> None:
    """Skip a print without booking it, or reopen a skipped one."""
    with _usage_lock:
        data = usage_load()
        e = next((e for e in data["prints"] if e.get("id") == entry_id), None)
        if e is None or entry_id in _booking or e.get("state") != ("skipped" if back else "pending"):
            return
        for r in e["rows"]:
            if back and r["state"] == "skipped":
                r["state"] = "open"
            elif not back and r["state"] != "booked":
                r.update({"state": "skipped", "error": "", "try": None})
        e["state"] = "pending" if back else _book_state(e["rows"])
        usage_save(data)
    log.info("%s a print's booking", "Reopened" if back else "Skipped")


def usage_retry() -> dict:
    """Resends bookings that Spoolman refused or couldn't take."""
    def key():
        return {(e["id"], r["slot"]) for e in usage_load()["prints"] if e.get("state") == "pending"
                for r in e.get("rows") or [] if r.get("state") == "error" and r.get("try")}

    with _usage_lock:
        was = key()
    for i in {k[0] for k in was}:
        usage_book(i, None, retry=True)
    with _usage_lock:
        left = len(was & key())
    if was:
        log.info("Resent %d failed booking(s): %d still failed", len(was), left)
    return {"sent": len(was) - left, "left": left}


def usage_undo(entry_id: str) -> None:
    """Add a booked print's grams back to its spools."""
    entry = _claim(entry_id, lambda e: e.get("state") == "booked")
    if entry is None:
        return
    done = {}
    try:
        for row in entry["rows"]:
            if row["state"] != "booked":
                continue
            try:
                spoolman_unuse(row["spool"], row["grams"])
            except Exception as exc:
                done[row["slot"]] = {"error": _spoolman_error(exc)}
                continue
            done[row["slot"]] = {"state": "undone", "error": ""}
            log.info("Added %.1f g back to Spoolman spool %s", row["grams"], row["spool"])
    finally:
        _settle(entry_id, done, {}, lambda e: None if any(r["state"] == "booked" for r in e["rows"])
                else e.update(state="undone"))


def usage_action(data: dict) -> dict:
    kind = data.get("type")
    if kind == "usage_mode":
        mode = data.get("mode") if data.get("mode") in USAGE_MODES else "ask"
        cfg_edit(lambda s: s.update(book_usage=mode, **({"stats_when_off": data["stats"] is True} if "stats" in data else {})))
        _local_sync()
    elif kind == "usage_book":
        usage_book(str(data.get("run") or ""), data.get("rows"))
    elif kind == "usage_undo":
        usage_undo(str(data.get("run") or ""))
    elif kind in ("usage_skip", "usage_reopen"):
        usage_skip(str(data.get("run") or ""), kind == "usage_reopen")
    return usage_state()


# Imported last, as these modules import this one too.
from .jobfile import _job_fetch, _store, _try_fetch, parse_waste
from .live.bambu import _where, tray_key
from .live.common import LIVE_STATES, _live, _live_lock
from .live.creality import cfs_name
from .live.links import _local_sync
from .live.moonraker import _mr_loaded
from .plate import _same_mat, colour_diff, plate_spools
from .printers import printer_by_id
from .spoolman import _spoolman_error, _tag_ids, spool_tags, spoolman_unuse, spoolman_use
from .stats import hist_note
from .tuning import _tag_index
