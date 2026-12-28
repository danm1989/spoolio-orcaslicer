# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import re
import time

from .core import DATA_DIR, _cells, _nsz, _spool_cache, cfg, cfg_edit, log
from .keys import DEC_RX, EXTS, NZ_ORDER, PRESET_RESERVED_KEYS
from .orca_sets import SET_NAMES

OS_KEY = "orca_settings"
DRY_AT, DRY_EVERY = "last_dried", "dry_days"
FS_SKIP = {"compatible_prints", "compatible_prints_condition", "filament_extruder_variant", "filament_self_index",
           "filament_ids", "filament_id", "setting_id", "base_id", "filament_settings_id", "inherits"}
FS_NAMES = {**SET_NAMES, "default_filament_colour": "Colour", "filament_density": "Density", "filament_cost": "Cost",
            "filament_diameter": "Diameter", "filament_flow_ratio": "Flow Ratio", "pressure_advance": "Pressure Advance",
            "filament_max_volumetric_speed": "Max Volumetric Speed", "filament_retraction_length": "Retraction Length",
            "filament_retraction_speed": "Retraction Speed"}
_fs: dict = {"pend": {}}
OS_BACKUP = DATA_DIR / "orca_settings_backup.jsonl"
BACKUP_MAX = 1024 * 1024
UNREADABLE = "Spoolio can't read the OrcaSlicer Settings in Spoolman, so it didn't change them. Fix that field in Spoolman first."


class OsUnreadable(ValueError):
    pass


def fs_label(k: str) -> str:
    return FS_NAMES.get(k) or " ".join(w.capitalize() for w in k.split("_")).replace("Gcode", "G-code")


def fs_show(v: object) -> str:
    """An OrcaSlicer setting value, short enough for one line."""
    t = str(v if v is not None else "")
    if t.startswith('"') and t.endswith('"') and len(t) > 1:
        t = t[1:-1].replace("\\n", "\n").replace('\\"', '"')
    if "\n" in t:
        n = len([x for x in t.split("\n") if x.strip()])
        return f"{n} line" + ("" if n == 1 else "s")
    return t if len(t) <= 40 else t[:37] + "..."


def _os(ex: object) -> dict:
    """The OrcaSlicer settings Spoolio keeps in Spoolman: {"*" or printer name: {key: serialized value}}."""
    return _os_read(ex)[0]


def _os_read(ex: object) -> tuple[dict, bool]:
    """_os, and whether writing it back would keep everything in the field, which may be typed by hand."""
    v = ex.get(OS_KEY) if isinstance(ex, dict) else None
    whole = True

    def pairs(p):
        nonlocal whole
        d = dict(p)
        whole = whole and len(d) == len(p)
        return d

    for _ in range(2):
        if not isinstance(v, str) or not v.strip():
            break
        try:
            v = json.loads(v, parse_int=str, parse_float=str, object_pairs_hook=pairs)
        except (ValueError, RecursionError):
            return {}, False
    if v is None or isinstance(v, str) and not v.strip():
        return {}, True
    if not isinstance(v, dict):
        return {}, False
    out = {}
    for sc, m in v.items():
        if not isinstance(m, dict):
            whole = False
            continue
        x = out[sc] = {}
        for k, val in m.items():
            if isinstance(val, bool):
                val = "1" if val else "0"
            if isinstance(val, str):
                x[k] = val
            elif val is not None:
                whole = False
    return out, whole


def _os_of(sp: dict, per: str, c: dict | None = None) -> dict:
    fx, sx = (sp.get("filament") or {}).get("extra"), sp.get("extra")
    f, s = (_os(fx), _os(sx) if per == "spool" else {}) if not c or c["sync"]["on"] else ({}, {})
    if c:
        if lk := _tleg(c, f"filament:{(sp.get('filament') or {}).get('id')}"):
            f = _tover(f, _tmap(fx, lk))
        if per == "spool" and (lk := _tleg(c, f"spool:{sp.get('id')}")):
            s = _tover(s, _tmap(sx, lk))
    if per != "spool":
        return f
    return {sc: {**f.get(sc, {}), **s.get(sc, {})} for sc in set(f) | set(s)}


NZ_SC = re.compile(r"^(?:(.*?)[\s@(]+)?(\d+\.\d+|\d+(?=\s*mm))\s*(?:mm)?\s*(?:nozzle)?\)?$", re.I)


def _osc(sc: str) -> tuple[str, str]:
    """A nozzle scope as (printer or "", size): "0.2", "0.2mm", "Ender 0.2mm", "Ender@0.2mm"."""
    m = NZ_SC.match(sc.strip())
    return ((m.group(1) or "").strip().casefold(), f"{float(m.group(2)):g}") if m else ("", "")


NZ_LONG = sorted(NZ_ORDER, key=len, reverse=True)


def _otype(sc: str, pns: set = frozenset()) -> tuple[str, str]:
    """ "H2C 0.6mm High Flow" -> ("H2C 0.6mm", "High Flow"), "X2D Bowden High Flow" -> ("X2D", "Bowden High Flow")."""
    s, out = sc.strip(), []
    for names in (NZ_LONG, EXTS):
        if s.casefold() in pns:
            break
        for t in names:
            if s.casefold().endswith(t.casefold()):
                rest = s[:-len(t)]
                if not rest or rest[-1] in " @(-":
                    s = rest.strip(" @(-")
                    out.insert(0, t)
                    break
    return s, " ".join(out)


def _tpart(t: str) -> tuple[str, str]:
    """ "Bowden High Flow" -> ("bowden", "high flow"), either part may be empty."""
    s = t.casefold()
    e = next((e.casefold() for e in EXTS if s.startswith(e.casefold())), "")
    return e, s[len(e):].strip()


def _tfit(t: str, n: str) -> bool:
    """Whether a scope's type covers one nozzle: "Bowden" and "High Flow" both cover "Bowden High Flow"."""
    (e, x), (ne, nx) = _tpart(t), _tpart(n)
    return (not e or e == ne) and (not x or x == nx)


def _trank(t: str) -> int:
    e, x = _tpart(t)
    return (2 if e else 0) + (1 if x else 0)


def _ohit(sc: str, pns: set, size: str, vnt: list) -> tuple[int, str] | None:
    """How specific a scope is for one preset, or None when it doesn't reach it.
    Nozzle size counts most (8), then printer (4), then extruder type (2), then nozzle type (1); 0 = "*"."""
    s = sc.strip()
    if s == "*":
        return 0, ""
    if s.casefold() in pns:
        return 4, ""
    rest, t = _otype(s, pns)
    if t and (len(vnt) < 2 or not any(_tfit(t, x) for x in vnt)):
        return None
    r = _trank(t)
    if not rest:
        return (r, t) if t else None
    if rest.casefold() in pns:
        return r + 4, t
    pn, sz = _osc(rest)
    if not sz or sz != size or (pn and pn not in pns):
        return None
    return r + 8 + (4 if pn else 0), t


def _oscope(printer: str = "", size: str = "", typ: str = "") -> str:
    return " ".join(x for x in (printer, f"{size}mm" if size else "", typ) if x) or "*"


def _os_hits(m: dict, pns: set, size: str, vnt: list | None = None) -> list[tuple[int, str, str]]:
    """The scopes that reach one preset, weakest first."""
    out = []
    for sc in m:
        h = _ohit(sc, pns, size, vnt or [])
        if h:
            out.append((h[0], sc, h[1]))
    return sorted(out)


def _os_sizes(m: dict, pns: set) -> set:
    """Nozzle sizes with their own values for this printer."""
    out = set()
    for sc in m:
        if sc != "*" and m[sc] and sc.strip().casefold() not in pns:
            pn, sz = _osc(_otype(sc, pns)[0])
            if sz and (not pn or pn in pns):
                out.add(sz)
    return out


def _os_res(m: dict, pns: set, size: str, vnt: list | None = None, base: str = "") -> dict:
    """{key: (scope, value)} for one preset. A nozzle type scope sets only that nozzle's cell of the value."""
    hits = _os_hits(m, pns, size, vnt)
    out = {}
    for k in {k for _, sc, _ in hits for k in m[sc]}:
        hk = [(r, sc, t) for r, sc, t in hits if k in m[sc]]
        if not any(t for _, _, t in hk):
            out[k] = (hk[-1][1], m[hk[-1][1]][k])
            continue
        vs = vnt or ["Standard"]
        bc = _cells(_bval(base, k)) if base else []
        cells, used = [], []
        for i, n in enumerate(vs):
            c = [(r, sc) for r, sc, t in hk if _tfit(t, n)]
            if c:
                sc = c[-1][1]
                v = _cells(m[sc][k])
                cells.append(v[i] if len(v) == len(vs) else v[0])
                used.append(sc)
            elif i < len(bc) and bc[i]:
                cells.append(bc[i])
            elif bc and bc[0]:
                cells.append(bc[0])
            else:
                cells = []
                break
        if cells:
            out[k] = (used[0] if len(set(used)) == 1 and len(used) == len(vs) else "by nozzle", ",".join(cells))
        else:
            plain = [(r, sc) for r, sc, t in hk if not t]
            if plain:
                out[k] = (plain[-1][1], m[plain[-1][1]][k])
    return out


def _apply_os(d: dict, m: dict, pns: set, size: str, base: str, own: set, vnt: list | None = None) -> dict:
    """Settings saved from OrcaSlicer, the most specific scope winning."""
    out: dict = {}
    for k, (sc, v) in _os_res(m, pns, size, vnt, base).items():
        if k in own or k in FS_SKIP or k in PRESET_RESERVED_KEYS:
            continue
        b = _orca_base(base, k)
        if b is None:
            continue
        if not _orca_fits(b, [x.strip() for x in re.split(r"[,;]", v.replace('"', "")) if x.strip()] or [v], k):
            log.warning("OrcaSlicer setting %s from Spoolman skipped: %r doesn't suit it", k, v)
            continue
        d[k] = v
        out[k] = (sc, v)
    if "1" in _cells((out.get("enable_pressure_advance") or ("", ""))[1]):
        d["enable_pressure_advance"] = "1"
    return out


def fs_list(per: str) -> list[dict]:
    """Filaments (or spools) with OrcaSlicer settings stored in Spoolman."""
    url = cfg().get("spoolman_url", "")
    c = parse_presets(cfg().get("presets"))
    if _spool_cache["url"] != url or not url:
        return []
    out, seen = [], set()
    for sp in _spool_cache["spools"]:
        if not isinstance(sp, dict) or sp.get("archived") or not isinstance(sp.get("filament"), dict):
            continue
        f = sp["filament"]
        for ent, h in (("filament", f),) + ((("spool", sp),) if per == "spool" else ()):
            m, whole = _os_read(h.get("extra"))
            if whole and not any(m.values()) or (ent, h.get("id")) in seen:
                continue
            seen.add((ent, h.get("id")))
            own = _tleg_keys(c, f"{ent}:{h.get('id')}")
            nm = " ".join(x for x in ((f.get("vendor") or {}).get("name"), f.get("name") or f.get("material")) if x) or "Filament"
            out.append({"ent": ent, "id": h.get("id"), "c": _first_hex(f), "name": f"Spool #{sp.get('id')} · {nm}" if ent == "spool" else nm,
                        "bad": not whole, "rows": [{"sc": sc, "k": k, "label": fs_label(k), "v": fs_show(v), "own": k in own}
                                 for sc in sorted(m, key=lambda x: (x != "*", x)) for k, v in sorted(m[sc].items())]})
    return out


def fs_scan() -> list[dict]:
    """Run on OrcaSlicer's own thread only: unsaved edits to the Spoolio preset open in OrcaSlicer."""
    c = parse_presets(cfg().get("presets"))
    api = _papi()
    if not (c["on"] and c["sync"]["on"] and _pmap and api):
        return []
    fc = api[0].filaments
    try:
        ed, sel = fc.edited_preset(), fc.selected_preset()
    except Exception as exc:
        log.warning("Couldn't read OrcaSlicer's filament preset: %s", exc)
        return []
    n = ed.name
    e = ours(n)
    if not e or not getattr(ed, "is_dirty", True) or e["json"]["name"] in (cfg().get("fs_never") or []):
        return []
    sp, f = e["spool"], e["spool"]["filament"]
    own = _tleg_keys(c, f"filament:{f.get('id')}", f"spool:{sp.get('id')}") | {"enable_pressure_advance"}
    try:
        size = _nsz(api[0].printers.selected_preset_name()) or e["size"]
    except Exception:
        size = e["size"]
    pr = e["printer"]["name"]
    spool = c["per"] == "spool"
    items = []
    for k in ed.config_keys():
        if k in own or k in FS_SKIP or k in PRESET_RESERVED_KEYS:
            continue
        nv, ov = ed.config_value(k), sel.config_value(k)
        if nv is None or nv == ov:
            continue
        x = {"id": f"{e['json']['name']}|{k}", "k": k, "label": fs_label(k), "new": nv, "old": ov, "full": nv,
                      "nshow": fs_show(nv), "oshow": fs_show(ov), "base": (e["os"].get(k) or (None, None))[1],
                      "preset": e["json"]["name"], "printer": pr, "size": size, "pns": e["pns"],
                      "vnt": e.get("vnt") or [], "bp": e["json"]["inherits"],
                      "nscope": f"{pr} {size}mm" if size else "",
                      "ent": "spool" if spool else "filament", "eid": sp.get("id") if spool else f.get("id"), "fid": f.get("id"),
                      "name": str(f.get("name") or f"Spool #{sp.get('id')}"), "c": _first_hex(f)}
        items += _fs_split(x)
    return items[:40]


def _tgts(new: list, old: list, vnt: list) -> list[tuple[str, list[int]]]:
    """The nozzle types one edit changed, as [(type, cells)]; a whole extruder is one when it got a single value.
    [("", [])] when the edit is for every nozzle."""
    if len(vnt) < 2 or not len(new) == len(old) == len(vnt) or not all(v == "nil" or re.fullmatch(DEC_RX, v) for v in new + old):
        return [("", [])]
    ch = [i for i in range(len(vnt)) if new[i] != old[i]]
    if not ch or len(ch) == len(vnt) and (not _mixed(vnt) or len(set(new)) == 1):
        return [("", [])]
    out = []
    for e in EXTS if _mixed(vnt) else ():
        xs = [i for i, n in enumerate(vnt) if _tfit(e, n)]
        if set(xs) <= set(ch) and len({new[i] for i in xs}) == 1:
            out.append((e, xs))
            ch = [i for i in ch if i not in xs]
    return out + [(vnt[i], [i]) for i in ch]


def _cell(v: object, i: int):
    c = _cells(v)
    return None if v is None else c[i] if i < len(c) else c[0]


def _fs_split(x: dict) -> list[dict]:
    """One edit as one row per nozzle type it changed."""
    nc, oc = _cells(x["new"]), _cells(x["old"])
    out = []
    for t, xs in _tgts(nc, oc, x["vnt"]):
        if not t:
            return [x]
        i = xs[0]
        same = len({oc[j] for j in xs}) == 1
        out.append({**x, "id": f"{x['id']}|{t}", "label": f"{x['label']} ({t})", "cell": i,
                    "new": ",".join(nc[j] if j in xs else v for j, v in enumerate(oc)),
                    "nshow": fs_show(nc[i]), "oshow": fs_show(oc[i] if same else ", ".join(oc[j] for j in xs))})
    return out


def fs_check(items: list[dict]) -> dict:
    """Marks the edits whose setting also changed in Spoolman since the last sync."""
    c = parse_presets(cfg().get("presets"))["sync"]
    got: dict = {}
    for x in items:
        key = (x["ent"], x["eid"])
        if key not in got:
            got[key] = _os((sm_req("GET", f"{x['ent']}/{x['eid']}") or {}).get("extra"))
        m = got[key]
        cur = _os_res(m, set(x["pns"]), x["size"], x["vnt"], x["bp"]).get(x["k"], (None, None))[1]
        bv, nv = x["base"], x["new"]
        if "cell" in x:
            cur, bv, nv = (_cell(v, x["cell"]) for v in (cur, bv, nv))
        x["clash"] = cur is not None and cur != bv and cur != nv
        x["sm"] = cur
        x["smshow"] = fs_show(cur) if cur is not None else ""
    own = _fs_own(items) if parse_presets(cfg().get("presets"))["extra_map"] else {}
    for x in items:
        x["own"] = own.get(x["id"])
    if c["clash"] == "spoolman":
        items = [x for x in items if not x["clash"]]
    elif c["clash"] == "orca":
        for x in items:
            x["clash"] = False
    _fs["pend"] = {x["id"]: x for x in items}
    return {"items": items, "auto": c["auto"], "scope": c["scope"]}


def _own_val(new: str, ft: str):
    """An OrcaSlicer value as the user's own Spoolman field holds it, or None when it doesn't fit."""
    v = _unser(new)
    if ft == "text":
        return v[0] if len(v) == 1 else new
    if len(v) != 1:
        return None
    if ft == "boolean" and v[0] in ("0", "1"):
        return v[0] == "1"
    if ft == "integer" and re.fullmatch(r"-?\d+", v[0]):
        return int(v[0])
    if ft == "float" and re.fullmatch(DEC_RX, v[0]):
        return float(v[0])
    return None


def _fs_own(items: list[dict]) -> dict:
    """{item id: [entity, id, value]} for edits a same-named field the user made in Spoolman can hold."""
    defs = {}
    for ent in ("spool", "filament"):
        try:
            defs[ent] = {f.get("key"): f.get("field_type") for f in sm_req("GET", f"field/{ent}") or [] if isinstance(f, dict)}
        except Exception as exc:
            log.warning("Couldn't read Spoolman's %s fields: %s", ent, exc)
            defs[ent] = {}
    out = {}
    for x in items:
        k = x["k"]
        for ent in (("spool", "filament") if x["ent"] == "spool" else ("filament",)):
            ft = defs[ent].get(k)
            if not ft or k == OS_KEY:
                continue
            eid = x["eid"] if ent == x["ent"] else x.get("fid")
            v = _own_val(x["full"], ft)
            if eid and v is not None:
                out[x["id"]] = [ent, eid, v]
            break
    return out


def _fs_write(ent: str, eid, fn) -> None:
    raw = (sm_req("GET", f"{ent}/{eid}") or {}).get("extra") or {}
    m, whole = _os_read(raw)
    if not whole:
        log.warning("Left the OrcaSlicer Settings of %s %s alone, as Spoolio can't read all of it", ent, eid)
        raise OsUnreadable(UNREADABLE)
    was = json.dumps(m, sort_keys=True)
    fn(m)
    m = {sc: x for sc, x in m.items() if x}
    if json.dumps(m, sort_keys=True) == was:
        return
    _os_backup(ent, eid, raw)
    _fields(ent, {OS_KEY: ("OrcaSlicer Settings", "text")})
    sm_patch(f"{ent}/{eid}", {"extra": _extra_raw({OS_KEY: json.dumps(m, sort_keys=True) if m else ""}, raw)})


def _os_backup(ent: str, eid, raw: dict) -> None:
    """Keeps the value about to be replaced. If it can't be saved, nothing is rewritten."""
    old = raw.get(OS_KEY)
    try:
        old = json.loads(old)
    except (TypeError, ValueError):
        pass
    if not old:
        return
    OS_BACKUP.parent.mkdir(parents=True, exist_ok=True)
    if OS_BACKUP.is_file() and OS_BACKUP.stat().st_size > BACKUP_MAX:
        OS_BACKUP.replace(OS_BACKUP.with_name(OS_BACKUP.name + ".1"))
    with open(OS_BACKUP, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "ent": ent, "id": eid, "value": old}) + "\n")


def _os_top(m: dict, hits: list, k: str, n: str) -> tuple | None:
    """The (scope, its type, value) one nozzle uses."""
    return next(((sc, t, m[sc][k]) for _, sc, t in reversed(hits) if k in m[sc] and _tfit(t, n)), None)


def _pa_on(m: dict, hits: list, sc: str, rank: int) -> None:
    """A pressure advance value does nothing while its switch is off."""
    for hr, s2, _ in hits:
        if hr > rank and m[s2].get("enable_pressure_advance") == "0":
            del m[s2]["enable_pressure_advance"]
    m.setdefault(sc, {})["enable_pressure_advance"] = "1"


def _fs_put(m: dict, x: dict, how: str) -> None:
    """One edit into orca_settings, cleared from the narrower scopes that would hide it here.
    When only some nozzle types changed, each goes in under its own nozzle type."""
    vnt, k = x.get("vnt") or [], x["k"]
    hits = _os_hits(m, set(x["pns"]), x["size"], vnt)
    r = {"all": 0, "printer": 4, "nozzle": 12}[how]
    nc, oc = _cells(x["new"]), _cells(x["old"])
    for t, xs in _tgts(nc, oc, vnt):
        rt = r + _trank(t)
        was = {i: _os_top(m, hits, k, n) for i, n in enumerate(vnt) if i not in xs} if t else {}
        for hr, sc, ht in hits:
            if hr > rt and (how == "all" or hr & 4) and (not t or any(_tfit(ht, vnt[i]) for i in xs)) or hr == 0 and how == "all" and x.get("own"):
                m[sc].pop(k, None)
        if how == "all" and x.get("own"):
            if k == "pressure_advance":
                _pa_on(m, hits, "*", 0)
            return
        same = len(nc) == len(vnt) > 1 and len(set(nc)) == 1 and re.fullmatch(DEC_RX, nc[0])
        v = nc[xs[0]] if t else nc[0] if same else x["new"]
        sc = next((s2 for hr, s2, ht in hits if hr == rt and ht == t), None) or \
            _oscope("" if r == 0 else x["printer"], x["size"] if r == 12 else "", t)
        m.setdefault(sc, {})[k] = v
        if k == "pressure_advance":
            _pa_on(m, hits, sc, rt)
        # The nozzles this edit isn't for keep the value they had.
        for i, w in was.items():
            if w and k not in m[w[0]]:
                m.setdefault(f"{w[0][:len(w[0]) - len(w[1])].strip()} {vnt[i]}".strip(), {})[k] = _cell(w[2], i)


def fs_apply(pick: object, never: bool = False) -> dict:
    """Saves the chosen OrcaSlicer edits to Spoolman. pick: {id: "nozzle" | "printer" | "all" | "skip"}."""
    pick = pick if isinstance(pick, dict) else {}
    items = [x for i, x in _fs["pend"].items() if pick.get(i) in ("printer", "all") or pick.get(i) == "nozzle" and x.get("nscope")]
    if never:
        names = {x["preset"] for x in _fs["pend"].values()}
        cfg_edit(lambda s: s.update(fs_never=(list(s.get("fs_never") or []) + sorted(names))[-200:]))
        _fs["pend"] = {}
        return {"ok": True, "n": 0, "never": True}
    try:
        by: dict = {}
        mine: dict = {}
        for x in items:
            by.setdefault((x["ent"], x["eid"]), []).append(x)
            if pick[x["id"]] == "all" and x.get("own"):
                ent, eid, v = x["own"]
                mine.setdefault((ent, eid), {})[x["k"]] = v
        for (ent, eid), vals in mine.items():
            raw = (sm_req("GET", f"{ent}/{eid}") or {}).get("extra") or {}
            sm_patch(f"{ent}/{eid}", {"extra": _extra_raw(vals, raw)})
            log.info("Saved %s to your own Spoolman %s fields", ", ".join(sorted(vals)), ent)
        for (ent, eid), xs in by.items():
            def edit(m, xs=xs):
                for x in xs:
                    _fs_put(m, x, pick[x["id"]])
            _fs_write(ent, eid, edit)
    except Exception as exc:
        log.warning("Saving OrcaSlicer settings to Spoolman failed: %s", exc)
        return {"ok": False, "error": _sm_err(exc)}
    _fs["pend"] = {}
    _spool_cache["time"] = 0.0
    log.info("Saved %d OrcaSlicer settings to Spoolman", len(items))
    if items:
        presets_sync(force=True)
    return {"ok": True, "n": len(items)}


def fs_remove(ent: object, eid: object, sc: object = None, k: object = None) -> dict:
    """Removes one stored setting, or all of them for a filament or spool when k is empty."""
    if ent not in ("filament", "spool") or not isinstance(eid, int):
        return {"ok": False, "error": "Unknown filament."}
    try:
        def edit(m):
            if not k:
                m.clear()
            else:
                m.get(str(sc), {}).pop(str(k), None)
        _fs_write(ent, eid, edit)
    except Exception as exc:
        log.warning("Removing OrcaSlicer settings from Spoolman failed: %s", exc)
        return {"ok": False, "error": _sm_err(exc)}
    _spool_cache["time"] = 0.0
    presets_sync(force=True)
    return {"ok": True}


from .presets import (
    _bval,
    _mixed,
    _orca_base,
    _orca_fits,
    _papi,
    _pmap,
    _unser,
    ours,
    parse_presets,
    presets_sync,
)
from .spoolman import _extra_raw, _fields, _first_hex, _sm_err, sm_patch, sm_req
from .tuning import _tleg, _tleg_keys, _tmap, _tover
