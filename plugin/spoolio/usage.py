# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import re
import threading
import time
import urllib.error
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
PLAN_SECS = 2 * 86400
# A send with no answer may still be applied late, so it isn't repeated sooner than this.
RESEND_WAIT = 60
UNCONFIRMED = "Spoolman didn't confirm this booking yet. Try again in a minute."
UNSAVED = "Couldn't save the booking list, so nothing was sent to Spoolman"
_usage: dict = {"plan": None}
# Messages for rows that couldn't be written to disk, so the page can still show them.
_unsaved: dict = {}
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


def usage_save(data: dict) -> bool:
    return _save(USAGE_FILE, data)


def usage_state() -> dict:
    enabled = source() == "spoolman"
    data = usage_load(_read_c)
    for e in data["prints"]:
        for r in e.get("rows") or []:
            if (e.get("id"), r.get("slot")) in _unsaved:
                r["error"] = _unsaved[e["id"], r["slot"]]
    return {"enabled": enabled, "mode": usage_mode(), "stats": cfg().get("stats_when_off") is True,
            "prints": data["prints"] if enabled else []}


def usage_plan(slots: list[dict], gcode: str = "") -> None:
    """Keeps the slice so the print that follows can be booked from it."""
    if source() != "spoolman":
        return
    used = [{key: slot[key] for key in ("n", "grams", "preset", "colour", "material")}
            for slot in slots if slot["grams"] > 0]
    _usage["plan"] = plan = {"slots": used, "time": time.time(), "job": None} if used else None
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


def _plan_for(ident: dict) -> list[dict] | None:
    """The sliced grams for this job: a fresh slice no job has used, or one this same file used."""
    plan, key = _usage["plan"], (ident["name"], ident["file"])
    if not plan or plan["job"] != key and (plan["job"] or time.time() - plan["time"] > PLAN_SECS):
        return None
    return plan["slots"]


def _plan_used(items: list[dict], ident: dict) -> None:
    """Keep the slice for the job whose grams came from it."""
    plan = _usage["plan"]
    if plan and plan["slots"] == items:
        plan["job"] = (ident["name"], ident["file"])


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


def _swapped(old: dict, new: dict) -> bool:
    """True when another spool is in this tray than when the print began."""
    if not old.get("tray_type"):
        return False
    before, after = (_tag_ids([t.get("tag_uid"), t.get("tray_uuid")]) for t in (old, new))
    return bool(before and after and before != after) \
        or any(old.get(key) != new.get(key) for key in ("tray_type", "tray_color")) \
        or bool(old.get("spool_id")) and old["spool_id"] != new.get("spool_id")


def _note_tray(dev_id: str, state: dict) -> list[tuple]:
    """Remember each tray that feeds the running print, and each whose spool changes. Holds _live_lock."""
    run, p = state.get("run"), state.get("prog") or {}
    gcode = str(p.get("gcode_state") or "").upper()
    if not run or gcode not in ("RUNNING", "PAUSE"):
        return []
    now = {tr["key"]: tr for tr in _loaded(state)}
    swapped = [tr["key"] for tr in run["trays"] if tr.get("key") in now and tr["key"] not in run.get("swapped", [])
               and _swapped(tr, now[tr["key"]])]
    if swapped:
        run["swapped"] = run.get("swapped", []) + swapped
        log.info("The spool changed in printer tray(s) %s during the print", swapped)
    t = tray_key(p)
    # Stage 6 is a filament runout; an external spool has no tag to show it was replaced.
    if gcode == "PAUSE" and _int(p.get("stg_cur"), 0) == 6:
        # With no tray active it could have been any of those that fed.
        out = [k for k in ([t] if 0 <= t <= 254 else run.get("used", [])) if k not in run.get("swapped", [])]
        if out:
            run["swapped"] = run.get("swapped", []) + out
            swapped += out
            log.info("The filament ran out in printer tray(s) %s", out)
    saved = [("save", dev_id, dict(run))] if swapped else []
    if gcode != "RUNNING" or _int(p.get("layer_num"), 0) < 1:
        return saved
    # Newer Bambu firmware reports the tray each filament was sent to.
    sent = p.get("mapping")
    if isinstance(sent, list) and sent != run.get("mapping"):
        run["mapping"] = list(sent)
        saved = [("save", dev_id, dict(run))]
        log.info("The printer's filament mapping: %s", sent)
    if not 0 <= t <= 254 or t in run.setdefault("used", []):
        return saved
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


def _best_fit(item: dict, trays: list[dict]) -> list[dict]:
    """The trays that fit, narrowed by filament code, then exact material, then exact colour."""
    fit = [tr for tr in trays if _fits(item, tr)]
    for same in (lambda tr: item.get("preset") and tr.get("tray_info_idx") == item["preset"],
                 lambda tr: _norm(tr.get("tray_type")) == _norm(item.get("material")),
                 lambda tr: colour_diff(item.get("colour") or "", _hex6(tr.get("tray_color"))) == 0):
        fit = [tr for tr in fit if same(tr)] or fit
    return fit


def _sent(run: dict, item: dict) -> int:
    """The tray the printer says this filament was sent to, or -1."""
    sent = run.get("mapping") or []
    return tray_key({"snow": {0: _int(sent[item["n"] - 1])}}) if 0 < item["n"] <= len(sent) else -1


def sure_trays(run: dict, items: list) -> dict:
    """{slot: tray} when what the printer reported leaves one way to read the print, else {}.

    Automatic booking needs this. run_tray only suggests.
    """
    keyed = {tr["key"]: tr for tr in run.get("trays") or [] if "key" in tr}
    used = run.get("used") or []
    if len(used) != len(items) or any(k not in keyed or k in run.get("swapped", []) for k in used):
        return {}
    sent = [_sent(run, item) for item in items]
    if items and min(sent) >= 0:
        if set(sent) != set(used) or len(set(sent)) != len(items) \
                or not all(_same_mat(i.get("material"), keyed[k].get("tray_type")) for i, k in zip(items, sent)):
            return {}
        # After a gap an identical tray may have taken over unseen.
        looks = [(tr.get("tray_type"), tr.get("tray_color")) for tr in keyed.values()]
        if run.get("gap") and any(looks.count((keyed[k].get("tray_type"), keyed[k].get("tray_color"))) > 1 for k in sent):
            return {}
        return {item["n"]: keyed[k] for item, k in zip(items, sent)}
    # Without that, two filaments sent to each other's trays look the same as two that weren't.
    if len(items) != 1:
        return {}
    tray = keyed[used[0]]
    if run.get("gap") and [tr for tr in keyed.values() if tr.get("tray_type") and _fits(items[0], tr)] != [tray]:
        return {}
    return {items[0]["n"]: tray}


def run_tray(run: dict, item: dict, count: int) -> dict | None:
    """The tray a filament slot printed from: the trays seen feeding the print come first."""
    trays = run.get("trays") or []
    if any("cfs" in tr for tr in trays):
        # The CFS says what each slot holds, so a filament goes to the one slot that fits it.
        fit = _best_fit(item, [tr for tr in trays if not tr.get("empty")])
        if fit:
            return fit[0] if len(fit) == 1 else None
        return trays[item["n"] - 1] if count == 1 and 0 < item["n"] <= len(trays) else None
    if any("tools" in tr for tr in trays):
        return next((tr for tr in trays if item["n"] - 1 in tr.get("tools", [])), None)
    keyed = {tr["key"]: tr for tr in trays if "key" in tr}
    used = [keyed[k] for k in run.get("used") or [] if k in keyed]
    gap = run.get("gap")
    sent = keyed.get(_sent(run, item))
    # Across a gap the mapped tray may have fed unseen.
    if sent and (not used or sent in used or gap and _same_mat(item.get("material"), sent.get("tray_type"))):
        return sent
    if count == 1 and len(used) == 1 and not gap:
        return used[0]
    slots = [tr for tr in trays if not tr.get("spare")]
    pos = slots[item["n"] - 1] if 0 < item["n"] <= len(slots) else None
    fit = _best_fit(item, used or trays)
    if fit:
        # Two that fit can't be told apart, and their order needn't be the slicer's. A better
        # one that wasn't seen feeding, or any second one after a gap, may have fed unseen.
        best = _best_fit(item, trays)
        unsure = len(fit) > 1 or fit[0] not in best or gap and len(best) > 1
        return None if unsure else fit[0]
    # Nothing fits: with several filaments, the slot's position says nothing about its tray.
    if count > 1:
        return None
    if gap:
        return used[0] if len(used) == 1 else None
    return pos if not used or pos in used else None


def _shared(run: dict, item: dict, items: list) -> bool:
    """True when two slots that fed the print both fit this filament, as after an AMS refill swap."""
    trays = run.get("trays") or []
    if any("cfs" in tr or "tools" in tr for tr in trays):
        return False
    others = {t.get("key") for t in (run_tray(run, i, len(items)) for i in items if i is not item) if t}
    used = set(run.get("used") or []) - others
    return sum(1 for tr in trays if tr.get("key") in used and _fits(item, tr)) > 1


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
        with _usage_lock:
            store = usage_load()
        state["loaded"] = True
        state["fresh"] = True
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
    elif fresh and run and not run.get("gap"):
        # The link was down or OrcaSlicer was closed, so trays may have fed unseen.
        run["gap"] = True
        events.append(("save", dev_id, dict(run)))
    if run is None:
        if fresh and gcode in ("FINISH", "FAILED") and state.get("last") and not same_job(state["last"], ident):
            events.append(("missed", dev_id, {"job": ident, "printer": state["name"],
                                              "result": "finished" if gcode == "FINISH" else "cancelled",
                                              "pct": pct, "link": state["link"]}))
        if gcode in ("IDLE", "FINISH", "FAILED"):
            state["idle_seen"] = True
        elif gcode in ("PREPARE", "RUNNING") and (state.get("idle_seen") or pct <= 2 or fresh):
            new = state.get("idle_seen") or pct <= 2
            plan = _plan_for(ident) if new else None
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
    if src == "slice" and run.get("job"):
        _plan_used(items, run["job"])
    url = cfg()["spoolman_url"]
    spools = (plate_spools(url) if url else None) or []
    by_id = {sp.get("id"): sp for sp in spools}
    share = run["pct"] / 100 if run["result"] == "cancelled" else 1.0
    rows = []
    matched = set()
    sure = {} if run.get("net") else sure_trays(run, [i for i in items if round(i["grams"] * share, 1) > 0])
    for item in items:
        tray = sure.get(item["n"]) or run_tray(run, item, len(items))
        if tray:
            matched.add(tray.get("key"))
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
        row = {"slot": item["n"], "grams": grams, "preset": item["preset"], "material": item["material"],
               "colour": item["colour"], "spool": spool["id"] if spool else None,
               "how": how if spool else "", "label": _spool_label(by_id[spool["id"]]) if spool else "",
               "state": "open", "error": "", "where": where, **{k: item[k] for k in ("ws", "wp") if k in item}}
        if tray and not spool:
            row["seen"] = {"how": how, **{k: tray[k] for k in ("tools", "cfs", "ff", "spool_id", "tag_uid", "tray_uuid")
                                          if k in tray}}
        if tray and tray.get("key") in run.get("swapped", []):
            row["error"] = "The spool in this slot changed during the print, so check it"
        elif not sure and _shared(run, item, items):
            row["error"] = "Two slots fed this filament, so check the spool"
        rows.append(row)
    # A tray fed the print but no filament was matched to it, so another match may be wrong.
    if not sure and set(run.get("used") or []) - matched:
        for row in rows:
            row["error"] = row["error"] or "Another slot also fed this print, so check the spools"
    # Nothing seen feeding across a gap means the tray could have been any of them.
    unseen = run.get("gap") and not run.get("used") and not run.get("net")
    late = bool(run.get("late") or unseen) or run["result"] == "unknown"
    # Booked without asking only with grams from the printer's own job file and one reading of which tray fed what.
    auto = bool(sure) and usage_mode() == "auto" and run["result"] == "finished" and src == "file" \
        and not (late or run.get("net"))
    if not sure and run["result"] == "finished" and not run.get("net"):
        for row in rows:
            row["error"] = row["error"] or "Spoolio couldn't tell which tray fed this print, so check the spools"
    with _live_lock:
        books = bool((_live["printers"].get(dev_id) or {}).get("books"))
    entry = {"id": run["id"], "printer": run["printer"], "name": run["name"], "result": run["result"],
             "pct": run["pct"], "time": time.time(), "rows": rows, "late": late, "src": src, "state": "pending",
             "tracked": books and bool(run.get("net")), "auto": auto,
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
                _note_history(dict(entry, nb=True), by_id)
                log.info("A print ended (%s, %d%%): recorded in Stats only", run["result"], run["pct"])
            return
        if rows:
            prints = [entry] + [e for e in data["prints"] if e.get("id") != entry["id"]]
            data["prints"] = prints[:USAGE_PRINTS]
            # Unbooked prints that drop off go to Stats as Not Booked.
            for e in prints[USAGE_PRINTS:]:
                if e.get("state") == "pending" and e.get("rows") and \
                        not any(r.get("state") == "booked" for r in e["rows"]):
                    _note_history(dict(e, nb=True), by_id)
        usage_save(data)
    if not rows:
        log.info("A print ended (%s, %d%%): no filament used, nothing to book", run["result"], run["pct"])
        return
    log.info("A print ended (%s, %d%%, grams from the %s): %d slots to book", run["result"], run["pct"],
             "job file" if src == "file" else "last slice", len(rows))
    if auto:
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


def _note_history(entry: dict, by_id: dict) -> None:
    try:
        hist_note(entry, by_id)
    except OSError as exc:
        log.warning("Stats could not be updated: %s", exc)


def _catch_up_history() -> None:
    """Bring Stats in line with bookings and undos it missed because its file couldn't be read."""
    def grams(rows):
        return sorted((str(r.get("spool")), r.get("grams")) for r in rows)

    with _usage_lock:
        try:
            known = {e.get("id"): e for e in hist_load()}
        except OSError:
            return
        for entry in usage_load()["prints"]:
            old = known.get(entry.get("id")) or {}
            booked = [r for r in entry.get("rows") or [] if r.get("state") == "booked"]
            if not old.get("nb") and grams(booked) != grams(old.get("rows") or []):
                _note_history(entry, {})


def _edit(entry_id: str, change) -> bool:
    """Change one listed print on disk. False when it couldn't be saved."""
    with _usage_lock:
        data = usage_load()
        entry = next((e for e in data["prints"] if e.get("id") == entry_id), None)
        if not entry:
            return False
        change(entry)
        return usage_save(data)


def _note_row(entry_id: str, slot: int, patch: dict) -> bool:
    def put(e):
        next(r for r in e["rows"] if r["slot"] == slot).update(patch)
        # An unsent row keeps the print on the list to book, even if OrcaSlicer closes now.
        if patch.get("state") == "error":
            e["state"] = "pending"

    saved = _edit(entry_id, put)
    if saved:
        _unsaved.pop((entry_id, slot), None)
    return saved


def _shift(spool: int, grams: float) -> None:
    """Keep the weights noted for unanswered sends right after Spoolio itself changes a spool."""
    with _usage_lock:
        data = usage_load()
        hit = False
        for r in (r for e in data["prints"] for r in e.get("rows") or []):
            if r.get("state") == "error" and (r.get("try") or {}).get("before") is not None and r["try"]["spool"] == spool:
                r["try"]["before"] = round(r["try"]["before"] + grams, 1)
                hit = True
            if r.get("state") == "booked" and r.get("back") is not None and r.get("spool") == spool:
                r["back"] = round(r["back"] + grams, 1)
                hit = True
        if hit:
            usage_save(data)


def _landed(sent: dict) -> bool:
    """True when a send that got no answer did reach Spoolman."""
    if sent.get("before") is None:
        return False
    try:
        used = spool_used(sent["spool"])
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            sent.pop("before")
            return False
        raise
    return used >= sent["before"] + sent["grams"] - 0.05


def _too_soon(sent: dict) -> bool:
    return sent.get("before") is not None and time.time() - sent.get("time", 0) < RESEND_WAIT


def _grams(pick: dict, row: dict) -> float:
    if "grams" not in pick:
        return row["grams"]
    try:
        return round(float(pick["grams"]), 1)
    except (TypeError, ValueError):
        return 0.0


def _choose(entry_id: str, row: dict, pick: dict, by_id: dict) -> None:
    """Keep what the user picked on the row, so that a resend sends it too."""
    patch = {}
    if "spool" in pick:
        spool = _int(pick["spool"]) if pick["spool"] not in (None, "") else None
        if spool != row["spool"]:
            label = _spool_label(by_id[spool]) if spool in by_id else f"spool {spool}" if spool is not None else ""
            patch = {"spool": spool, "seen": None, "how": "", "label": label}
    grams = _grams(pick, row)
    if 0 < grams <= 5000 and grams != row["grams"]:
        patch["grams"] = grams
    if patch:
        row.update(patch)
        _note_row(entry_id, row["slot"], patch)


def _settle(entry_id: str, done: dict, by_id: dict, final) -> None:
    with _usage_lock:
        _booking.discard(entry_id)
        data = usage_load()
        entry = next((e for e in data["prints"] if e.get("id") == entry_id), None)
        if entry is None:
            log.warning("A print left the booking list while Spoolman was being updated")
            return
        for row in entry["rows"]:
            patch = done.get(row["slot"], {})
            now, sent = row.get("try") or {}, patch.get("try") or {}
            if now.get("time") and now["time"] == sent.get("time"):
                # The copy on disk allows for what Spoolio booked to the same spool since.
                patch = {k: v for k, v in patch.items() if k != "try"}
            row.update(patch)
        final(entry)
        if usage_save(data):
            for row in entry["rows"]:
                if done.get(row["slot"], {}).get("error") != UNSAVED:
                    _unsaved.pop((entry_id, row["slot"]), None)
        _note_history(entry, by_id)


def _booked(spool: int, grams: float, row: dict, by_id: dict) -> dict:
    label = _spool_label(by_id[spool]) if spool in by_id else row.get("label") or f"spool {spool}"
    log.info("Booked %.1f g to Spoolman spool %s", grams, spool)
    return {"state": "booked", "error": "", "spool": spool, "grams": grams, "label": label, "try": None}


def usage_book(entry_id: str, chosen: list | None, retry: bool = False) -> None:
    """Book the open rows to their spools; chosen holds manual picks. retry resends only failed rows."""
    url = cfg()["spoolman_url"]
    by_id = {sp.get("id"): sp for sp in (plate_spools(url) if url else None) or []}
    entry = _claim(entry_id, lambda e: e.get("state") != "booked")
    if entry is None:
        return
    done = {}
    try:
        if retry:
            chosen = [{"slot": r["slot"]} for r in entry["rows"] if r["state"] == "error" and r.get("try")]
        wanted = {}
        for item in chosen if isinstance(chosen, list) else []:
            if isinstance(item, dict):
                wanted[_int(item.get("slot"))] = item
        for row in entry["rows"]:
            slot, sent = row["slot"], row.get("try") or {}
            if row["state"] == "booked" or (retry or row["state"] == "skipped") and slot not in wanted:
                continue
            pick = wanted.get(slot, {})
            _choose(entry_id, row, pick, by_id)
            try:
                if _landed(sent):
                    done[slot] = _booked(sent["spool"], sent["grams"], row, by_id)
                    _note_row(entry_id, slot, done[slot])
                    continue
            except Exception as exc:
                done[slot] = {"state": "error", "error": _spoolman_error(exc), "try": sent}
                continue
            if _too_soon(sent):
                done[slot] = {"state": "error", "error": UNCONFIRMED, "try": sent}
                continue
            grams = _grams(pick, row)
            if grams == 0 and "grams" in pick:
                done[slot] = {"state": "skipped", "error": "", "try": None}
                continue
            spool = row["spool"]
            if spool is None and row.get("seen"):
                found = match_spool(row["seen"], list(by_id.values()))
                if found:
                    spool = found["id"]
                    row["how"], row["label"] = row["seen"]["how"], _spool_label(found)
                    _note_row(entry_id, slot, {"spool": spool, "how": row["how"], "label": row["label"]})
            if spool in (None, -1) or not 0 < grams <= 5000:
                # The user took the spool off a row whose send never landed.
                if "spool" in pick and spool is None and sent:
                    done[slot] = {"state": "open", "error": "", "try": None}
                continue
            attempt = {"spool": spool, "grams": grams}
            try:
                attempt["before"] = spool_used(spool)
                attempt["time"] = time.time()
                # Written down first, so a crash during the send is checked next time, not repeated.
                if not _note_row(entry_id, slot, {"state": "error", "error": UNCONFIRMED, "spool": spool, "try": attempt}):
                    _unsaved[entry_id, slot] = UNSAVED
                    done[slot] = {"state": "error", "error": UNSAVED, "try": None}
                    continue
                spoolman_use(spool, grams)
            except Exception as exc:
                if not _unanswered(exc):
                    attempt.pop("before", None)
                done[slot] = {"state": "error", "error": _spoolman_error(exc), "try": attempt}
                _note_row(entry_id, slot, done[slot])
                continue
            done[slot] = _booked(spool, grams, row, by_id)
            _note_row(entry_id, slot, done[slot])
            _shift(spool, grams)
    finally:
        _settle(entry_id, done, by_id, lambda e: e.update(state=_book_state(e["rows"])))


def _book_state(rows: list) -> str:
    if any(r["state"] not in ("booked", "skipped") for r in rows):
        return "pending"
    return "booked" if any(r["state"] == "booked" for r in rows) else "skipped"


def usage_skip(entry_id: str, back: bool = False) -> None:
    """Skip a print without booking it, or reopen a skipped one."""
    entry = _claim(entry_id, lambda e: e.get("state") == ("skipped" if back else "pending"))
    if entry is None:
        return
    done = {}
    try:
        for r in entry["rows"]:
            if back and r["state"] == "skipped":
                done[r["slot"]] = {"state": "open"}
            elif not back and r["state"] != "booked":
                sent = r.get("try") or {}
                try:
                    landed = _landed(sent)
                except Exception as exc:
                    done[r["slot"]] = {"error": _spoolman_error(exc)}
                    continue
                if not landed and _too_soon(sent):
                    done[r["slot"]] = {"error": UNCONFIRMED}
                    continue
                done[r["slot"]] = _booked(sent["spool"], sent["grams"], r, {}) if landed else \
                    {"state": "skipped", "error": "", "try": None}
    finally:
        _settle(entry_id, done, {}, lambda e: e.update(state="pending" if back else _book_state(e["rows"]),
                                                       auto=False))
    log.info("%s a print's booking", "Reopened" if back else "Skipped")


def usage_retry() -> dict:
    """Resends bookings that Spoolman refused or couldn't take."""
    def key():
        return {(e["id"], r["slot"]) for e in usage_load()["prints"] if e.get("state") == "pending"
                for r in e.get("rows") or [] if r.get("state") == "error" and r.get("try")
                or e.get("auto") and r.get("state") == "open" and (r.get("spool") is not None or r.get("seen"))}

    _catch_up_history()
    with _usage_lock:
        was = key()
        auto = {e["id"] for e in usage_load()["prints"] if e.get("auto")}
    for i in {k[0] for k in was}:
        usage_book(i, None, retry=i not in auto)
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
            slot, spool, grams, target = row["slot"], row["spool"], row["grams"], row.get("back")
            try:
                used = spool_used(spool)
                # An earlier undo that got no answer may already have reached Spoolman.
                if target is None or used >= target + grams - 0.05:
                    target = round(max(0.0, used - grams), 1)
                    if not _note_row(entry_id, slot, {"back": target}):
                        _unsaved[entry_id, slot] = UNSAVED
                        done[slot] = {"error": UNSAVED, "back": None}
                        continue
                    spool_set_used(spool, target)
                    _shift(spool, -grams)
            except Exception as exc:
                done[slot] = {"error": _spoolman_error(exc)}
                if not _unanswered(exc):
                    done[slot]["back"] = None
                continue
            done[slot] = {"state": "undone", "error": "", "back": None}
            _note_row(entry_id, slot, done[slot])
            log.info("Added %.1f g back to Spoolman spool %s", grams, spool)
    finally:
        _settle(entry_id, done, {}, lambda e: e.update(auto=False, **(
            {} if any(r["state"] == "booked" for r in e["rows"]) else {"state": "undone"})))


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


from .jobfile import _job_fetch, _store, _try_fetch, parse_waste
from .live.bambu import _where, tray_key
from .live.common import LIVE_STATES, _live, _live_lock
from .live.creality import cfs_name
from .live.links import _local_sync
from .live.moonraker import _mr_loaded
from .plate import _norm, _same_mat, colour_diff, plate_spools
from .printers import printer_by_id
from .spoolman import (
    _spoolman_error,
    _tag_ids,
    _unanswered,
    spool_set_used,
    spool_tags,
    spool_used,
    spoolman_use,
)
from .stats import hist_load, hist_note
from .tuning import _tag_index
