# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import os
import re
import threading
import time

import orca

from .core import (
    CACHE_SECS,
    COLOUR_TOLERANCE,
    DEFAULT_MARGIN,
    MR_ERRORS,
    NOTICE_DELAY,
    NOTICE_MAX,
    REPEAT_SECS,
    TAIL_BYTES,
    AuthError,
    _spool_cache,
    cfg,
    log,
    source_name,
    split_list,
    spool_key,
    support_type,
)


def read_tail(path: str) -> list[str]:
    size = os.path.getsize(path)
    with open(path, "rb") as handle:
        handle.seek(max(0, size - TAIL_BYTES))
        return handle.read().decode("utf-8", "replace").splitlines()


def parse_usage(lines: list[str]) -> list[float]:
    """Grams per filament slot, from the last ``; filament used [g] = ...`` footer line."""
    for line in reversed(lines):
        if line.startswith("; filament used [g] ="):
            return [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", line.split("=", 1)[1])]
    return []


def plate_slots(ctx, grams: list[float]) -> list[dict]:
    """Every filament slot the slicer reports, with how much of it this plate uses."""
    names = split_list(ctx.config_value("filament_settings_id"))
    colours = split_list(ctx.config_value("filament_colour"))
    materials = split_list(ctx.config_value("filament_type"))
    vendors = split_list(ctx.config_value("filament_vendor"))
    ams = "bambu" in str(ctx.config_value("printer_model") or "").lower()

    def at(items: list[str], i: int) -> str:
        return items[i] if i < len(items) else ""

    return [
        {"n": i + 1, "grams": used, "preset": at(names, i), "colour": at(colours, i),
         "material": at(materials, i), "vendor": at(vendors, i), "ams": ams}
        for i, used in enumerate(grams)
    ]


def colour_diff(first: str, second: str) -> float | None:
    def rgb(value):
        digits = (value or "").strip().lstrip("#")[:6]
        if not re.fullmatch(r"[0-9a-fA-F]{6}", digits):
            return None
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))

    a, b = rgb(first), rgb(second)
    return None if a is None or b is None else sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def _norm(text: object) -> str:
    return re.sub(r"[^a-z0-9+]", "", str(text or "").lower())


def _mat(text: object) -> str:
    """A material for comparing, with every support spelling written like "PLA-S"."""
    sup = support_type(text)
    return sup.lower() + "s" if sup else _norm(text)


def _same_mat(slicer: object, spool: object) -> bool:
    """Equal, or one is a variant of the other ("PLA" and "PLA Matte" or "PLA+")."""
    first, second = _mat(slicer), _mat(spool)
    return bool(first) and bool(second) and (first.startswith(second) or second.startswith(first))


def match_spools(slot: dict, spools: list[dict]) -> list[dict]:
    """Spools that could be what is loaded in a slot: same vendor and material, close colour."""
    wants_support = "support" in slot["preset"].lower()
    vendor = _norm(slot["vendor"])
    found = []
    for spool in spools:
        filament = spool.get("filament") or {}
        if spool.get("archived") or not isinstance(spool.get("remaining_weight"), (int, float)):
            continue
        support = "support" in str(filament.get("name", "")).lower() or bool(support_type(filament.get("material")))
        if support != wants_support:
            continue
        if vendor and vendor != "generic":
            theirs = _norm((filament.get("vendor") or {}).get("name"))
            if not theirs or (vendor not in theirs and theirs not in vendor):
                continue
        if not _same_mat(slot["material"], filament.get("material")):
            continue
        distance = colour_diff(slot["colour"], filament.get("color_hex"))
        if distance is not None and distance <= COLOUR_TOLERANCE:
            exact = _mat(slot["material"]) == _mat(filament.get("material"))
            found.append((distance, exact, spool))
    # An exact colour beats a near one, and an exact material beats a variant.
    pool = [item for item in found if item[0] <= 1] or found
    return [spool for *_, spool in [item for item in pool if item[1]] or pool]


def group_slots(slots: list[dict]) -> list[dict]:
    """Slots holding the same filament. The AMS moves on to another spool of it when one runs out,
    so their use is added up and compared with the spools' combined weight."""
    groups: dict[tuple, dict] = {}
    for slot in slots:
        key = (_norm(slot["preset"]), _norm(slot["vendor"]), _norm(slot["material"]),
               slot["colour"].lstrip("#").upper()[:6])
        group = groups.setdefault(key, {"slot": slot, "pool": 0, "used": []})
        group["pool"] += 1
        if slot["grams"] > 0:
            group["used"].append(slot)
    return [group for group in groups.values() if group["used"]]


def check_group(group: dict, spools: list[dict], margin: int) -> dict:
    """ok, mixed (depends which spools are loaded), barely, short, or unknown (no spool)."""
    slot, pool = group["slot"], group["pool"]
    matches = match_spools(slot, spools)
    need = sum(used["grams"] for used in group["used"])
    result = {"slot": slot, "slots": [used["n"] for used in group["used"]], "need": need,
              "margin": margin, "pool": pool, "matches": len(matches), "status": "unknown",
              "ams": bool(slot.get("ams")), "ids": [spool.get("id") for spool in matches]}
    if not matches:
        return result
    padded = need * (1 + margin / 100)
    weights = sorted((spool["remaining_weight"] for spool in matches), reverse=True)
    best, worst = sum(weights[:pool]), sum(weights[-pool:])
    if worst >= padded:
        status = "ok"
    elif best >= padded:
        status = "mixed"
    elif best >= need:
        status = "barely"
    else:
        status = "short"
    ranked = sorted(matches, key=lambda spool: spool["remaining_weight"], reverse=True)
    fullest = ranked[0]
    name = (fullest.get("filament") or {}).get("name") or ""
    total = sum(spool.get("initial_weight") or (spool.get("filament") or {}).get("weight") or 0
                for spool in ranked[:pool])
    return {**result, "status": status, "have": best, "worst": worst, "padded": padded,
            "name": name, "total": total, "spool_colour": (fullest.get("filament") or {}).get("color_hex")}


def fmt_grams(grams: float) -> str:
    # The epsilon makes a half such as 296.15 round up, matching the slicer's own figure.
    grams += 1e-9
    return f"{grams / 1000:.2f} kg" if grams >= 1000 else f"{grams:.1f} g"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def slot_label(result: dict) -> str:
    slot, numbers = result["slot"], result["slots"]
    preset = slot["preset"].split("@")[0].strip()
    named = preset or " ".join(part for part in (slot["vendor"], slot["material"]) if part)
    name = result.get("name") or " ".join(part for part in (named, slot["colour"]) if part)
    which = "slot " if len(numbers) == 1 else "slots "
    return f"{which}{_join([str(n) for n in numbers])} ({name})"


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:] + "."


def _need(result: dict) -> str:
    grams = fmt_grams(result["need"])
    if len(result["slots"]) == 1:
        return f"needs {grams} of filament"
    return f"need {grams} of filament together"


def _supply(result: dict) -> str:
    count, have = min(result["pool"], result["matches"]), fmt_grams(result["have"])
    if count == 1:
        return f"the spool has {have}"
    return f"the {count} spools have {have} between them"


def _tracked(result: dict) -> str:
    if result["matches"] >= result["pool"]:
        return ""
    return f" (only {result['matches']} of {result['pool']} matching spools are in {source_name()})"


def plate_notice(results: list[dict]) -> tuple[str, str] | None:
    """The one notification for a slice: ``("warning" | "info", text)``."""
    label, grams = slot_label, fmt_grams
    where = " in the AMS" if any(r["ams"] for r in results) else ""
    short = [r for r in results if r["status"] == "short"]
    mixed = [r for r in results if r["status"] == "mixed"]
    barely = [r for r in results if r["status"] == "barely"]

    def short_part(r: dict) -> str:
        return _sentence(f"{label(r)} {_need(r)} but {_supply(r)}{_tracked(r)}")

    def mixed_part(r: dict, prefix: str = "") -> str:
        count = min(r["pool"], r["matches"])
        if count == 1:
            body = (f"of {r['matches']} matching spools the fullest has {grams(r['have'])} and "
                    f"the smallest has {grams(r['worst'])}, so make sure the right one is loaded")
        else:
            body = (f"the {count} fullest of {r['matches']} matching spools hold "
                    f"{grams(r['have'])} and the {count} smallest hold {grams(r['worst'])}, "
                    "so make sure the right ones are loaded")
        return _sentence(f"{prefix}{label(r)} {_need(r)}; {body}")

    def barely_part(r: dict, prefix: str = "") -> str:
        return _sentence(f"{prefix}{label(r)} {_need(r)} ({grams(r['padded'])} with the "
                         f"{r['margin']}% margin) and {_supply(r)}{_tracked(r)}")

    if short:
        kind, parts = "warning", [f"not enough filament loaded{where}."]
        parts += [short_part(r) for r in short]
        parts += [mixed_part(r, "also check: ") for r in mixed]
        parts += [barely_part(r, "also barely enough: ") for r in barely]
    elif mixed:
        kind, parts = "warning", [f"not enough filament may be loaded{where}."]
        parts += [mixed_part(r) for r in mixed]
        parts += [barely_part(r, "also barely enough: ") for r in barely]
    elif barely:
        kind, parts = "warning", ["barely enough filament."] + [barely_part(r) for r in barely]
    else:
        kind, parts = "info", []
        fine = [r for r in results if r["status"] == "ok"]
        unknown = [r for r in results if r["status"] == "unknown"]
        if len(fine) > 3:
            numbers = sorted(n for r in fine for n in r["slots"])
            parts.append(f"quantity OK for slots {_join([str(n) for n in numbers])}.")
        elif fine:
            parts.append("quantity OK.")
            parts += [_sentence(f"{label(r)} {_need(r)}, {_supply(r)}") for r in fine]
        if unknown:
            many = sum(len(r["slots"]) for r in unknown) > 1
            outcome = "so they weren't checked" if many else "so it wasn't checked"
            names = _join([label(r) for r in unknown])
            sentence = _sentence(f"no spool found for {names}, {outcome}")
            parts.append(sentence if parts else sentence[:1].lower() + sentence[1:])
        if not parts:
            return None
    return kind, "Spoolio: " + " ".join(parts)


def fit_text(text: str, limit: int = NOTICE_MAX) -> str:
    """Whole sentences only: what doesn't fit is dropped and counted, never cut mid-sentence."""
    if len(text) <= limit:
        return text
    sentences = re.split(r"(?<=\.) ", text)
    for keep in range(len(sentences) - 1, 0, -1):
        note = f" (+{len(sentences) - keep} more, see the log)"
        shown = " ".join(sentences[:keep])
        if len(shown) + len(note) <= limit:
            return shown + note
    return text[:limit - 1] + "\u2026"


_recent: dict[str, float] = {}
_plate: dict = {"payload": None, "slots": [], "margin": DEFAULT_MARGIN, "page": None}


def is_repeat(text: str) -> bool:
    """True if this exact notice was shown moments ago, so re-slicing doesn't stack warnings."""
    now = time.monotonic()
    expired = [key for key, shown in _recent.items() if now - shown > REPEAT_SECS]
    for old in expired:
        del _recent[old]
    if text in _recent:
        return True
    _recent[text] = now
    return False


def push_notice(kind: str, text: str) -> bool:
    text = fit_text(text)
    ui = orca.host.ui
    push = getattr(ui, "push_notification", None)
    level_name = "WarningNotificationLevel" if kind == "warning" else "RegularNotificationLevel"
    level = getattr(ui, level_name, None)
    if push is None or level is None:
        log.info("Notifications are not available in this build: %s", text)
        return False
    for call in (lambda: push(level, text), lambda: push(text, level)):
        try:
            call()
            return True
        except TypeError:
            continue
        except Exception:
            log.exception("push_notification failed")
            return False
    log.warning("push_notification accepted neither (level, text) nor (text, level)")
    return False


_fetch_lock = threading.Lock()


def plate_spools(url: str) -> list[dict] | None:
    """The spool list, from the cache when it is fresh; None if Spoolman can't be reached."""
    with _fetch_lock:
        age = time.monotonic() - _spool_cache["time"]
        if _spool_cache["url"] == url and age < CACHE_SECS:
            return _spool_cache["spools"]
        result = load_spools()
        return result["spools"] if result["ok"] else None


def plate_rows(results: list[dict]) -> list[dict]:
    rows = []
    for r in results:
        slot, numbers, status = r["slot"], r["slots"], r["status"]
        many = len(numbers) > 1
        preset = slot["preset"].split("@")[0].strip()
        name = r.get("name") or preset or " ".join(p for p in (slot["vendor"], slot["material"]) if p)
        need, have, count = fmt_grams(r["need"]), r.get("have", 0), min(r["pool"], r["matches"])
        total = r.get("total") or max(have, r["need"])
        if status == "unknown":
            headline, detail = "Not checked", f"no spool found for {'these slots' if many else 'this slot'}"
        else:
            headline = {"ok": "Quantity OK", "barely": "Barely enough", "short": "Not enough",
                        "mixed": "Check the spool" + ("s" if count > 1 else "")}[status]
            if status == "mixed":
                detail = f"{need} needed \u00b7 matching spools hold {fmt_grams(r['worst'])} to {fmt_grams(have)}"
            elif count > 1:
                detail = f"{need} needed \u00b7 {fmt_grams(have)} across {count} spools"
            elif status == "ok" and r["matches"] == 1:
                detail = f"{need} needed \u00b7 leaves {fmt_grams(have - r['need'])}"
            elif status == "ok":
                detail = f"{need} needed \u00b7 every matching spool has at least {fmt_grams(r['worst'])}"
            else:
                detail = f"{need} needed \u00b7 {fmt_grams(have)} left"
        rows.append({
            "slots": ("Slots " if many else "Slot ") + " + ".join(str(n) for n in numbers),
            "first": min(numbers), "name": name,
            "meta": " \u00b7 ".join(p for p in (slot["vendor"], f"{len(numbers)} slots, pooled" if many else "") if p),
            "colour": slot["colour"], "status": status, "headline": headline, "detail": detail,
            "fill": round(min(1.0, have / total), 3), "need_pct": round(min(1.0, r["need"] / total), 3),
            "spool_colour": r.get("spool_colour") or slot["colour"],
            "ids": r["ids"],
        })
    return rows


def send_plate(payload: dict | None) -> None:
    page = _plate["page"]
    if page is None:
        return
    try:
        page.post_message(payload or {"type": "plate_clear"})
    except Exception:
        log.exception("Could not update the plate panel")


def show_plate(slots: list[dict], margin: int, results: list[dict] | None) -> None:
    payload = ({"type": "plate", "time": time.strftime("%H:%M"), "rows": plate_rows(results)}
               if results else None)
    _plate.update(payload=payload, slots=slots, margin=margin)
    send_plate(payload)


def clear_plate() -> None:
    _plate["payload"] = None
    send_plate(None)


def recheck() -> None:
    slots, margin = _plate["slots"], _plate["margin"]
    if not slots:
        return
    try:
        show_plate(slots, margin, check_plate(slots, margin, fresh=True)[1])
    except Exception:
        log.exception("Plate re-check failed")


def check_plate(slots: list[dict], margin: int, fresh: bool = False) -> tuple[tuple | None, list | None]:
    """The notice for a plate and its per-group results (None when the spool source couldn't be checked)."""
    key = spool_key()
    if fresh:
        _spool_cache["time"] = float("-inf")
    spools = plate_spools(key) if key else None
    if not key:
        return ("info", "Spoolio: no Spoolman address is set up yet, "
                        "so the filament quantity wasn't checked."), None
    if spools is None:
        return ("info", f"Spoolio: couldn't reach {source_name()}, "
                        "so the filament quantity wasn't checked."), None
    results = [check_group(group, spools, margin) for group in group_slots(slots)]
    log.info("Plate check: %s", ", ".join(
        f"slot {'+'.join(str(n) for n in r['slots'])} {r['status']}" for r in results))
    return plate_notice(results), results


_sliced: dict = {"preset": "", "slots": [], "payload": None}


def heads_fill(slots: list[dict], preset: str, pid: str = "") -> dict | None:
    """Put the sliced filaments on the toolheads, or MMU gates, of the non-Bambu printer they are for."""
    _sliced.update(preset=preset, slots=slots)
    cfg = printers_cfg()
    was = json.dumps(cfg)
    net = [p for p in cfg if p["type"] in NET and p["units"] and not reports(p)]
    if not net or not preset or not slots or slots[0].get("ams"):
        return None
    if pid:
        for q in cfg:
            q["orca"] = preset if q["id"] == pid else "" if q["orca"] == preset else q["orca"]
    p = next((x for x in net if x["orca"] == preset), None)
    if p is None:
        if len(net) > 1 or net[0]["orca"]:
            return {"preset": preset, "choose": [x["id"] for x in net]}
        p = net[0]
        p["orca"] = preset
    with _live_lock:
        st = _live["printers"].get(p["id"]) or {}
        gates = [dict(g) for g in st.get("gates") or []]
        busy = (st.get("prog") or {}).get("gcode_state") in LIVE_STATES
    hh = bool(gates)
    held = set() if p.get("no_ext") else {x for u in p["units"] if u["kind"] == "ext" for x in u["slots"] if x}
    unit = None if hh else next((u for u in p["units"] if u["kind"] == "mmu"), None) or \
        next((u for u in p["units"] if u["kind"] == "tool"), None)
    out = {"preset": preset, "printer": p["id"], "time": time.strftime("%H:%M"), "rows": []}
    spools = plate_spools(spool_key()) if spool_key() else None
    if hh or unit is None or spools is None:
        if json.dumps(cfg) != was:
            save_printers(cfg)
        if hh:
            return hh_remap(out, p["id"], slots, gates, spools, busy, held)
        return dict(out, error="unit" if unit is None else "spools")
    placed: set[str] = set()
    for i, slot in enumerate(slots[:len(unit["slots"])]):
        ids = [str(x["id"]) for x in match_spools(slot, spools) if str(x["id"]) not in placed]
        cur = unit["slots"][i]
        row = {"n": i, "kind": unit["kind"], "colour": slot["colour"],
               "name": slot["preset"].split("@")[0].strip() or slot["material"]}
        ext = held.intersection(ids)
        if cur not in ids and ext:
            held -= ext
            placed |= ext
            out["rows"].append(dict(row, kind="ext", state="kept", count=1))
            continue
        state = "kept" if cur in ids else "set" if len(ids) == 1 else "pick" if ids else "none"
        if state == "set":
            for q in cfg:
                for u in q["units"]:
                    u["slots"] = [None if x == ids[0] else x for x in u["slots"]]
            unit["slots"][i] = ids[0]
        if state in ("set", "kept"):
            placed.add(unit["slots"][i])
        out["rows"].append(dict(row, state=state, count=len(ids)))
    if json.dumps(cfg) != was:
        save_printers(cfg)
    log.info("Filled %s from the slice: %s", unit["kind"], ", ".join(f"{r['n']} {r['state']}" for r in out["rows"]))
    return out


def hh_plan(slots: list[dict], gates: list[dict], spools: list[dict] | None,
            held: set = frozenset()) -> tuple[list[dict], dict]:
    """The Happy Hare gate each sliced tool should use: its spool, else its filament, else material and colour."""
    ttg = {t: g for g, x in enumerate(gates) for t in x.get("tools") or []}
    per = parse_presets(cfg().get("presets"))["per"] == "spool"
    full = [g for g, x in enumerate(gates) if not x["empty"] or x["spool_id"]]
    new, rows = dict(ttg), []
    for slot in slots:
        t = slot["n"] - 1
        if slot.get("grams", 1) <= 0:
            continue
        name = slot["preset"]
        e = ours(name)
        if e and per:
            ids = {e["spool"].get("id")}
        elif e:
            fid = (e["spool"].get("filament") or {}).get("id")
            ids = {sp.get("id") for sp in spools or [] if (sp.get("filament") or {}).get("id") == fid} or \
                {e["spool"].get("id")}
        else:
            ids = {sp["id"] for sp in match_spools(slot, spools)} if spools else set()
        hit = [g for g in full if gates[g]["spool_id"] in ids]
        if not hit and held.intersection(map(str, ids)):
            continue
        if not hit:
            def near(g: dict) -> bool:
                d = colour_diff(slot["colour"], g["tray_color"])
                return _same_mat(slot["material"], g["tray_type"]) and (d is None or d <= COLOUR_TOLERANCE)
            hit = [g for g in full if not gates[g]["spool_id"] and near(gates[g])]
        cur = ttg.get(t, -1)
        state = "kept" if cur in hit else "set" if len(hit) == 1 else "pick" if hit else "none"
        if t >= len(gates):
            state = "over"
        if state == "set":
            new[t] = hit[0]
        rows.append({"n": t, "kind": "tool", "state": state, "count": len(hit), "gate": new.get(t, -1), "was": cur,
                     "colour": slot["colour"], "name": name.split("@")[0].strip() or slot["material"]})
    return rows, new


def hh_remap(out: dict, pid: str, slots: list[dict], gates: list[dict], spools, busy: bool,
             held: set = frozenset()) -> dict:
    """Point each sliced tool at the Happy Hare gate holding its filament."""
    rows, new = hh_plan(slots, gates, spools, held)
    out.update(hh=True, rows=rows)
    if not any(r["state"] == "set" for r in rows):
        return out
    if busy:
        return dict(out, error="busy")
    size = len(gates)
    cmd = "MMU_TTG_MAP MAP=" + ",".join(str(new.get(t, t)) for t in range(size)) + " QUIET=1"
    link = (_local.get(pid) or {}).get("link")
    try:
        if not link:
            raise OSError("no live link")
        mr_gcode(link, cmd)
    except (AuthError, *MR_ERRORS) as exc:
        log.warning("Couldn't remap the Happy Hare gates: %s", exc)
        return dict(out, error="send")
    with _live_lock:
        st = _live["printers"].get(pid)
        if st and st.get("gates"):
            for g, x in enumerate(st["gates"]):
                x["tools"] = [t for t in range(size) if new.get(t) == g]
            st["changed"] = time.monotonic()
    log.info("Remapped Happy Hare from the slice: %s", cmd)
    return out


def run_heads(slots: list[dict], preset: str, pid: str = "") -> None:
    time.sleep(NOTICE_DELAY)
    try:
        _sliced["payload"] = heads_fill(slots, preset, pid)
        send_heads()
    except Exception:
        log.exception("Filling the toolheads failed")


def send_heads() -> None:
    page = _plate["page"]
    if page is None or _sliced["payload"] is None:
        return
    try:
        page.post_message({"type": "heads", "heads": _sliced["payload"], "printers": printer_state()["printers"]})
    except Exception:
        log.exception("Could not update the printer panel")


def run_check(slots: list[dict], margin: int) -> None:
    time.sleep(NOTICE_DELAY)
    try:
        notice, results = check_plate(slots, margin)
        show_plate(slots, margin, results)
        if notice and not is_repeat(notice[1]):
            log.info("Plate notice (%s): %s", *notice)
            push_notice(*notice)
    except Exception:
        log.exception("Plate check failed")


from .live.common import LIVE_STATES, _live, _live_lock, _local
from .live.moonraker import mr_gcode
from .presets import ours, parse_presets
from .printers import NET, printer_state, printers_cfg, reports, save_printers
from .spoolman import load_spools
