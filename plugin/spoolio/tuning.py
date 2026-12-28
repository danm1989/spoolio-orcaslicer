# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import time

from .core import (
    NOTICE_DELAY,
    _bg,
    _cells,
    _int,
    _nsz,
    _num_or,
    _spool_cache,
    cfg,
    cfg_edit,
    log,
    source,
)
from .keys import EXTS, NZ, NZ_KEYS, PA_BY, PA_BYN, SZ, SZ_KEYS, TUNE, TUNE_KEYS, TUNE_OLD


def _nmap(v: object, n: int = 30) -> dict:
    return {str(k)[:n]: x for k, y in v.items() if (x := _num_or(y)) is not None and not isinstance(y, bool)} \
        if isinstance(v, dict) else {}


def _pbn(v: object) -> dict:
    """PA_BYN: {printer: {nozzle: number}}."""
    return {str(p)[:40]: m for p, x in v.items() if (m := _nmap(x))} if isinstance(v, dict) else {}


def _xv(ex: object, key: str):
    """A Spoolman extra value as a number, or for PA_BY a {printer name: number} map."""
    v = _dec(ex.get(key) if isinstance(ex, dict) else None)
    if key == PA_BY:
        return _nmap(v, 40)
    if key == PA_BYN:
        return _pbn(v)
    if key in NZ_KEYS:
        return _nmap(v)
    if key in SZ_KEYS:
        return _nmap(v, 60)
    return _num_or(v) if not isinstance(v, bool) else None


def _tvals(ex: object) -> dict:
    out = {t[0]: _xv(ex, t[1]) for t in TUNE}
    for k, old in TUNE_OLD.items():
        if out[k] is None:
            out[k] = _xv(ex, old)
    out["by"], out["byn"] = _xv(ex, PA_BY), _xv(ex, PA_BYN)
    out["nz"] = {t[0]: _xv(ex, t[1] + NZ) for t in TUNE}
    out["sz"] = {t[0]: _xv(ex, t[1] + SZ) for t in TUNE}
    return out


def _tfmt(v) -> str:
    return f"{float(v):.10g}"


def _tkeys(c: dict) -> list[str]:
    t = c.get("tune") or {}
    return [x[0] for x in TUNE if t.get("on") and (t.get("keys") or {}).get(x[0])]


def _tleg(c: dict, who: str = "") -> list[str]:
    """Advanced Tuning keys still read from Spoolio's old tuning fields: all of them until the move to
    orca_settings, then only for a "filament:3" or "spool:7" the move had to leave."""
    t = c.get("tune") or {}
    return _tkeys(c) if not t.get("moved") or who in (t.get("held") or ()) else []


def _skeys_of(keys: list[str]) -> set:
    k = {x[3] for x in TUNE if x[0] in keys}
    return k | {"enable_pressure_advance"} if "pressure_advance" in k else k


def _tleg_keys(c: dict, *who: str) -> set:
    return _skeys_of([k for w in who or ("",) for k in _tleg(c, w)])


def _town(c: dict) -> set:
    """Spoolman fields that were Advanced Tuning's own, moved or not: not hand-made OrcaSlicer fields."""
    return _skeys_of(_tkeys(c))


def _tmap(ex: object, keys) -> dict:
    """The old tuning fields of one filament or spool, as orca_settings scopes."""
    tv, out = _tvals(ex), {}

    def put(sc, k, v):
        if v is not None:
            out.setdefault(str(sc), {})[next(t[3] for t in TUNE if t[0] == k)] = _tfmt(v)
    for k in keys:
        put("*", k, tv[k])
        for n, v in (tv["nz"].get(k) or {}).items():
            put(n, k, v)
        for sc, v in (tv["sz"].get(k) or {}).items():
            put(sc, k, v)
    if "pa" in keys:
        for p, v in tv["by"].items():
            put(p, "pa", v)
        for p, m in tv["byn"].items():
            for n, v in m.items():
                put(f"{p} {n}", "pa", v)
    for x in out.values():
        if "pressure_advance" in x:
            x["enable_pressure_advance"] = "1"
    return out


def _tover(m: dict, t: dict) -> dict:
    """orca_settings with Advanced Tuning's values on top. Tuning wins in the same scope; a more specific saved setting still wins."""
    out = {sc: dict(x) for sc, x in m.items()}
    for sc, x in t.items():
        for s2 in [s for s in out if s.casefold() == sc.casefold()]:
            for k in x:
                out[s2].pop(k, None)
        out.setdefault(sc, {}).update(x)
    return {sc: x for sc, x in out.items() if x}


def _n1(v: object):
    return _num_or(_cells(v)[0])


def tune_orca() -> dict:
    """Flow ratio and the rest from the filament preset being edited in OrcaSlicer."""
    api = _papi()
    if not api:
        return {"ok": False, "error": "This version of OrcaSlicer can't share its presets."}
    pb = api[0]
    try:
        p = pb.filaments.edited_preset()
        pr = pb.printers.selected_preset_name()
    except Exception as exc:
        return {"ok": False, "error": f"Couldn't read OrcaSlicer's filament preset: {exc}"}
    vals = {t[0]: _n1(p.config_value(t[3])) for t in TUNE}
    vnt = _nzs(p.config_value("filament_extruder_variant"))
    nz = {}
    if len(vnt) > 1:
        for t in TUNE:
            col = [_num_or(x) for x in _cells(p.config_value(t[3]))]
            m = {n: col[i] for i, n in enumerate(vnt) if i < len(col) and col[i] is not None}
            if len(set(m.values())) > 1:
                for e in EXTS if _mixed(vnt) else ():
                    xs = [n for n in m if _tfit(e, n)]
                    if xs and len({m[n] for n in xs}) == 1:
                        m = {e: m[xs[0]], **{n: v for n, v in m.items() if n not in xs}}
                nz[t[0]] = m
    groups = _groups(pb)
    c = parse_presets(cfg().get("presets"))
    who = next((x["name"] for x in printers_cfg()
                if pr in groups.get(c["printers"].get(x["id"], {}).get("group") or _guess(x, groups), [])), "")
    name = p.name.split("/")[-1] if p.name.startswith("_local/") else p.name
    return {"ok": True, "vals": vals, "nz": nz, "printer": who, "preset": name, "size": _nsz(pr), "both": _mixed(vnt)}


def _tune_item(src: str, sp: dict, p: dict, k: str, old, new, lvl: str, ext: str = "") -> dict | None:
    if new is None or old is not None and abs(float(new) - float(old)) < 1e-6:
        return None
    f = sp.get("filament") or {}
    iid = f"{f.get('id')}|{sp.get('id') if lvl == 'spool' else ''}|{p['id']}{ext and "/" + ext}|{k}|{new}"
    if iid in (cfg().get("tune_skip") or []):
        return None
    return {"id": iid, "src": src, "fid": f.get("id"), "sid": sp.get("id"), "lvl": lvl, "k": k, "ext": ext,
            "label": next(t[2] for t in TUNE if t[0] == k) + (f" ({ext})" if ext else ""), "pid": p["id"], "printer": p["name"],
            "name": str(f.get("name") or f"Spool #{sp.get('id')}"), "c": _first_hex(f), "old": old, "new": new}


def _fs_poke() -> None:
    c = parse_presets(cfg().get("presets"))
    if not (c["on"] and c["sync"]["on"] and _pmap):
        return
    time.sleep(NOTICE_DELAY)
    page = _plate["page"]
    if page is not None:
        page.post_message({"type": "fs_poke"})


_tix: dict = {"src": None, "all": set(), "live": {}}


def _tag_index() -> tuple[set, dict]:
    """All RFID tags, and tag -> spool for spools not archived, for the cached spool list."""
    sps = _spool_cache["spools"]
    if _tix["src"] is not sps:
        al, lv = set(), {}
        for sp in sps:
            t = set(sp["rfid_tags"]) if isinstance(sp.get("rfid_tags"), list) else spool_tags(sp)
            al |= t
            if not sp.get("archived"):
                lv.update(dict.fromkeys(t, sp))
        _tix.update(src=sps, all=al, live=lv)
    return _tix["all"], _tix["live"]


def live_tune() -> list[dict]:
    """Bambu AMS trays whose calibrated pressure advance (K) differs from what Spoolio's preset uses."""
    c = parse_presets(cfg().get("presets"))
    url = cfg().get("spoolman_url", "")
    if not (c["on"] and c["sync"]["on"]) or _tleg(c) or _spool_cache["url"] != url:
        return []
    tags = _tag_index()[1]
    prs = {p["id"]: p for p in printers_cfg()}
    out = []
    with _live_lock:
        states = [dict(st) for st in _live["printers"].values() if st.get("kind") != "net" and st.get("link") in prs]
    for st in states:
        trays = [(n, t) for n, u in st["units"].items() for t in u.values()] + ([(None, st["ext"])] if st["ext"] else [])
        for n, t in trays:
            if _int(t.get("cali_idx"), -1) < 0:
                continue
            sp = next((tags[i] for i in _tag_ids(t.get("tray_uuid")) if i in tags), None)
            k = _num_or(t.get("k"))
            if not sp or k is None:
                continue
            if _tleg(c, f"filament:{(sp.get('filament') or {}).get('id')}") or _tleg(c, f"spool:{sp.get('id')}"):
                continue
            p = prs[st["link"]]
            g = c["printers"].get(p["id"], {}).get("group") or ""
            pns = {p["name"].casefold(), g.casefold()} - {""}
            e, vnt = "", []
            if g in _snap["ext"]:
                # Direct drive and Bowden need their own value, so ask only when the AMS says which one it feeds.
                e = _snap["ext"][g].get((st.get("feeds") or {}).get(n), "")
                if not e:
                    continue
                vnt = [f"{e} {x}" for x in _snap["nz"].get(g) or ["Standard"]] * 2
            cur = _os_res(_os_of(sp, c["per"], c), pns, "", vnt).get("pressure_advance")
            mine = c["per"] == "spool" and any("pressure_advance" in x for sc, x in _os(sp.get("extra")).items()
                                               if (_otype(sc, pns)[0] if e else sc.strip()).casefold() in pns)
            it = _tune_item("printer", sp, p, "pa", _n1(cur[1]) if cur else None, k, "spool" if mine else "fil", e)
            if it:
                out.append(it)
    return out


TM_OLD = TUNE_KEYS | NZ_KEYS | SZ_KEYS | {PA_BY, PA_BYN} | set(TUNE_OLD.values())


def _tm_where(sc: str) -> str:
    return "All Printers" if sc == "*" else sc


def _tm_name(ent: str, e: dict) -> str:
    f = e.get("filament") or {} if ent == "spool" else e
    nm = " ".join(x for x in ((f.get("vendor") or {}).get("name"), f.get("name") or f.get("material")) if x) or "Filament"
    return f"Spool #{e.get('id')} · {nm}" if ent == "spool" else nm


def tm_scan() -> dict:
    """What moving Advanced Tuning's old fields into orca_settings would copy, and what it has to leave."""
    c = parse_presets(cfg().get("presets"))
    keys = _tkeys(c)
    held = c["tune"]["held"] if c["tune"]["moved"] else None
    rows = {t[3]: {"k": t[0], "label": t[2], "fil": 0, "spool": 0, "to": []} for t in TUNE if t[0] in keys}
    todo, skipped, n, hid = [], [], 0, 0
    ents = [("filament", sm_req("GET", "filament") or [])]
    if c["per"] == "spool" or any(x.startswith("spool:") for x in held or ()):
        ents.append(("spool", sm_req("GET", "spool?allow_archived=true") or []))
    for ent, items in ents:
        for e in items:
            if not isinstance(e, dict) or not isinstance(e.get("extra"), dict):
                continue
            if held is not None and f"{ent}:{e.get('id')}" not in held:
                continue
            t = _tmap(e["extra"], keys)
            m, whole = _os_read(e["extra"])
            if not t:
                continue
            tc = {sc.casefold(): x for sc, x in t.items()}
            new = sum(1 for sc, x in m.items() for k, v in x.items() if k in tc.get(sc.casefold(), {}) and tc[sc.casefold()][k] != v)
            if not whole:
                log.warning("Can't move the tuning values of %s %s: Spoolio can't read all of its OrcaSlicer Settings",
                            ent, e.get("id"))
                skipped.append({"ent": ent, "id": e.get("id"), "name": _tm_name(ent, e)})
                continue
            hid += new
            for sc, x in t.items():
                for k in x:
                    r = rows.get(k)
                    if not r:
                        continue
                    r["fil" if ent == "filament" else "spool"] += 1
                    w = _tm_where(sc)
                    if w not in r["to"]:
                        r["to"].append(w)
                    n += 1
            todo.append((ent, e.get("id"), t))
    return {"ok": True, "rows": [r for r in rows.values() if r["fil"] or r["spool"]], "n": n, "hidden": hid,
            "todo": todo, "skipped": skipped, "legacy": held is None}


def _leaves(v: object) -> int:
    if isinstance(v, dict):
        return sum(_leaves(x) for x in v.values())
    return 0 if v in (None, "", []) else 1


def _tm_copied(ex: dict, key: str, m: dict, own: set) -> bool:
    """Whether orca_settings holds everything one old field does. A value Advanced Tuning used may have changed
    since the move; one it never used has to match."""
    n = _leaves(_dec(ex.get(key)))
    if not n:
        return True
    t = _tmap({key: ex[key]}, [x[0] for x in TUNE])
    vals = [(sc, k, v) for sc, x in t.items() for k, v in x.items() if k != "enable_pressure_advance"]
    if len(vals) != n:
        return False
    for sc, k, v in vals:
        cur = next((x[k] for s, x in m.items() if s.casefold() == sc.casefold() and k in x), None)
        if cur is None or k not in own and any(_num_or(x) != _num_or(v) for x in _cells(cur)):
            return False
    return True


def _tm_fields() -> tuple[list[dict], list[str]]:
    """Spoolio's old tuning fields that are safe to delete, and the names of those holding values to keep."""
    own = _town(parse_presets(cfg().get("presets")))
    out, kept = [], set()
    for ent, path in (("filament", "filament"), ("spool", "spool?allow_archived=true")):
        fs = [{"ent": ent, "key": f.get("key")} for f in sm_req("GET", f"field/{ent}") or []
              if isinstance(f, dict) and f.get("key") in TM_OLD]
        out += fs
        for e in (sm_req("GET", path) or []) if fs else []:
            ex = e.get("extra") if isinstance(e, dict) else None
            if isinstance(ex, dict):
                m = _os(ex)
                used = own if ent == "filament" else set()
                kept |= {f["key"] for f in fs if not _tm_copied(ex, f["key"], m, used)}
    return [f for f in out if f["key"] not in kept], sorted(kept)


def _tm_done(skipped: list | tuple = (), moving: bool = False) -> None:
    def put(st):
        p = st["presets"] = parse_presets(st.get("presets"))
        if moving or not p["tune"]["moved"]:
            p["sync"]["on"] = True
        p["tune"]["moved"] = True
        p["tune"]["held"] = [f"{x['ent']}:{x['id']}" for x in skipped]
    cfg_edit(put)


def tm_apply() -> dict:
    """Copies Advanced Tuning's values into orca_settings, tuning winning in its own scopes. Old fields stay."""
    try:
        sc = tm_scan()
        for ent, eid, t in sc["todo"]:
            _fs_write(ent, eid, lambda m, t=t: (lambda new: (m.clear(), m.update(new)))(_tover(m, t)))
        _tm_done(sc["skipped"], bool(sc["n"]))
        fields, kept = _tm_fields()
    except Exception as exc:
        log.warning("Moving tuning values failed: %s", exc)
        return {"ok": False, "error": _sm_err(exc)}
    log.info("Moved %d tuning values into OrcaSlicer Settings", sc["n"])
    _spool_cache["time"] = 0.0
    _bg(presets_sync, None, True)
    return {"ok": True, "n": sc["n"], "fields": fields, "kept": kept, "skipped": sc["skipped"]}


def tm_delete() -> dict:
    """Deletes Spoolio's old tuning fields from Spoolman, once their values are in orca_settings."""
    c = parse_presets(cfg().get("presets"))
    if _tleg(c) or c["tune"]["held"]:
        return {"ok": False, "error": "Move your tuning values first, so nothing is lost."}
    try:
        fields, kept = _tm_fields()
        for f in fields:
            sm_req("DELETE", f"field/{f['ent']}/{f['key']}")
    except Exception as exc:
        log.warning("Deleting the old tuning fields failed: %s", exc)
        return {"ok": False, "error": _sm_err(exc)}
    _spool_cache["time"] = 0.0
    log.info("Deleted old tuning fields: %s", ", ".join(f"{f['ent']}.{f['key']}" for f in fields))
    return {"ok": True, "n": len(fields), "kept": kept}


def tm_state(auto: bool) -> dict | None:
    c = parse_presets(cfg().get("presets"))
    off = {"ok": True, "n": 0, "fields": [], "kept": [], "rows": [], "skipped": [], "off": True}
    if source() != "spoolman" or not c["on"]:
        return off
    try:
        if _tleg(c) or c["tune"]["held"]:
            if auto and cfg().get("tm_later"):
                return None
            sc = tm_scan()
            sc.pop("todo")
            if not sc["n"]:
                _tm_done(sc["skipped"])
                if not sc["skipped"]:
                    fields, kept = _tm_fields()
                    return {**off, "off": False, "fields": fields, "kept": kept}
            return sc
        if c["tune"]["moved"]:
            fields, kept = _tm_fields()
            return {**off, "off": False, "fields": fields, "kept": kept}
    except Exception as exc:
        log.warning("Checking the old tuning fields failed: %s", exc)
        return None
    return off


def tune_items() -> list[dict]:
    seen = set(cfg().get("tune_skip") or [])
    return [x for x in live_tune() if x["id"] not in seen][:12]


def tune_apply(ids: object, save: bool) -> dict:
    """Saves a calibrated pressure advance to that printer's OrcaSlicer Settings, or stops asking about it."""
    want = set(ids) if isinstance(ids, list) else set()
    items = [x for x in tune_items() if x["id"] in want]
    if not save:
        cfg_edit(lambda s: s.update(tune_skip=(list(s.get("tune_skip") or []) + [x["id"] for x in items])[-300:]))
        return {"ok": True}
    n, left = 0, []
    try:
        for x in items:
            ent, eid = ("spool", x["sid"]) if x["lvl"] == "spool" else ("filament", x["fid"])

            def edit(m, x=x):
                pc, e = x["printer"].casefold(), x["ext"]
                for sc in list(m):
                    rest, t = _otype(sc, {pc})
                    if t and rest.casefold() == pc and (not e or _tpart(t)[0] == e.casefold()):
                        m[sc].pop("pressure_advance", None)
                to = _oscope(x["printer"], "", e)
                sc = next((k for k in m if k.strip().casefold() == to.casefold()), to)
                m.setdefault(sc, {}).update(pressure_advance=_tfmt(x["new"]), enable_pressure_advance="1")
            try:
                _fs_write(ent, eid, edit)
                n += 1
            except OsUnreadable:
                left.append(x["name"])
    except Exception as exc:
        log.warning("Saving tuning to Spoolman failed: %s", exc)
        return {"ok": False, "error": _sm_err(exc)}
    log.info("Saved %d calibrated pressure advance values to Spoolman", n)
    _spool_cache["time"] = 0.0
    if n:
        _bg(presets_sync, None, True)
    names = ", ".join(dict.fromkeys(left))
    if left and not n:
        return {"ok": False, "error": f"Spoolio can't read the OrcaSlicer Settings of {names} in Spoolman, "
                                      "so it didn't change them. Fix that field in Spoolman first."}
    return {"ok": True, "n": n, "left": names}


from .live.common import _live, _live_lock
from .plate import _plate
from .presets import (
    _dec,
    _groups,
    _guess,
    _mixed,
    _nzs,
    _papi,
    _pmap,
    _snap,
    parse_presets,
    presets_sync,
)
from .printers import printers_cfg
from .spoolman import _first_hex, _sm_err, _tag_ids, sm_req, spool_tags
from .sync_all import (
    OsUnreadable,
    _fs_write,
    _os,
    _os_of,
    _os_read,
    _os_res,
    _oscope,
    _otype,
    _tfit,
    _tpart,
)
