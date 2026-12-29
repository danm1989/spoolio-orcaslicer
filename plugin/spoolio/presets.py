# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import math
import re
import shutil
import threading
import time
from pathlib import Path

import orca

from .core import (
    DATA_DIR,
    PLUGIN_NAME,
    PLUGIN_VERSION,
    _cells,
    _fnum,
    _int,
    _nsz,
    _num_or,
    _spool_cache,
    _write,
    cfg,
    log,
    parse_flag,
    source,
    support_type,
)
from .keys import (
    BED_KEYS,
    DEC_RX,
    EXTS,
    NZ_ORDER,
    ORCA_BOOL,
    ORCA_INT,
    ORCA_PCT,
    PRESET_RESERVED_KEYS,
    TAKE,
    TEMP_PREVIEW_KEYS,
    TUNE,
)
from .orca_sets import ENUMS, SETS

PRESET_ID = "spoolio"
NOZZLE_RE = re.compile(r"\s*[(\-]?\s*\d+(?:\.\d+)?\s*(?:mm\s*)?nozzle\)?", re.I)
_pst: dict = {"n": 0, "time": "", "err": "", "skipped": []}
_pmap: dict = {}
_psync = threading.Lock()


def ours(name: str) -> dict | None:
    return _pmap.get(name.split("/", 2)[-1] if name.startswith("_local/") else name)


def _skip_msg(skipped: list[dict], per: str, sfx: bool | None = None) -> str:
    if not skipped:
        return ""
    if sfx is None:
        sfx = parse_presets(cfg().get("presets"))["sfx"]
    noun = "spool" if per == "spool" else "filament"
    n = len(skipped)
    head = ", ".join(f"{x['name']} ({x['mat']})" for x in skipped[:3])
    more = f" (+{n - 3} more)" if n > 3 else ""
    return (
        f"No OrcaSlicer preset created for {n} {noun}{'' if n == 1 else 's'} "
        f"(no matching OrcaSlicer material): {head}{more}. "
        + ("Update the material in Spoolman to one OrcaSlicer knows to include them." if sfx else
           "Update the material in Spoolman (for example PLA Silk to PLA), or turn on Ignore Material Suffixes, to include them.")
    )


def _post_preset_warn(skipped: list[dict], per: str) -> None:
    try:
        _pwarn(skipped, per)
    except Exception:
        log.exception("Could not show the preset warning")


def _pwarn(skipped: list[dict], per: str) -> None:
    page = _plate["page"]
    if page is not None:
        key = "|".join(f"{x['name']}:{x['mat']}" for x in skipped)
        fids = (
            sorted({x["fid"] for x in skipped if x.get("fid") is not None})
            if per == "filament" else []
        )
        sids = (
            sorted({x["sid"] for x in skipped if x.get("sid") is not None})
            if per == "spool" else []
        )
        page.post_message({
            "type": "preset_warn",
            "msg": _skip_msg(skipped, per),
            "key": key,
            "fids": fids,
            "sids": sids,
        })


def parse_presets(value: object) -> dict:
    v = value if isinstance(value, dict) else {}
    pr = v.get("printers") if isinstance(v.get("printers"), dict) else {}
    bs = v.get("bases") if isinstance(v.get("bases"), dict) else {}
    us = v.get("use") if isinstance(v.get("use"), dict) else {}
    tk = v.get("take") if isinstance(v.get("take"), dict) else {}
    tn = v.get("tune") if isinstance(v.get("tune"), dict) else {}
    tnk = tn.get("keys") if isinstance(tn.get("keys"), dict) else {}
    sy = v.get("sync") if isinstance(v.get("sync"), dict) else {}
    return {"on": parse_flag(v.get("on"), default=False),
            "per": "spool" if v.get("per") == "spool" else "filament",
            "name": " ".join(str(v.get("name") or "").split())[:120] or PNAME,
            "base": "pick" if v.get("base") == "pick" else "auto",
            "sfx": parse_flag(v.get("sfx"), default=False),
            "printers": {str(k)[:32]: {"on": parse_flag(x.get("on"), default=False),
                                       "group": str(x.get("group") or "")[:120]}
                         for k, x in list(pr.items())[:8] if isinstance(x, dict)},
            "bases": {str(k)[:24]: str(x)[:120] for k, x in list(bs.items())[:40] if isinstance(x, str)},
            "use": {str(k)[:16]: [str(i)[:32] for i in x[:8]] for k, x in list(us.items())[-500:]
                    if isinstance(x, list) and x},
            "take": {k: parse_flag(tk.get(k)) for k in TAKE},
            "extra_map": parse_flag(v.get("extra_map"), default=False),
            "sync": {"on": parse_flag(sy.get("on"), default=False), "auto": parse_flag(sy.get("auto"), default=False),
                     "scope": "all" if sy.get("scope") == "all" else "printer",
                     "clash": sy.get("clash") if sy.get("clash") in ("spoolman", "orca") else "ask"},
            "tune": {"on": parse_flag(tn.get("on"), default=False), "moved": parse_flag(tn.get("moved"), default=False),
                     "held": [str(x)[:24] for x in tn["held"][:500]] if isinstance(tn.get("held"), list) else [],
                     "keys": {t[0]: parse_flag(tnk.get(t[0]), default=False) for t in TUNE}}}


def _papi():
    """OrcaSlicer's preset bundle and local bundle reload, or None before OrcaSlicer 2.5.0."""
    h = getattr(orca, "host", None)
    pb = getattr(h, "preset_bundle", None)
    rl = getattr(getattr(getattr(h, "preset", None), "bundles", None), "reload_local", None)
    return (pb(), rl) if callable(pb) and callable(rl) else None


def _reload():
    rl = getattr(getattr(getattr(getattr(orca, "host", None), "preset", None), "bundles", None), "reload_local", None)
    return rl if callable(rl) else None


def _strs(v: object) -> list[str]:
    """A serialized string-list setting, like '"PLA";"PETG"', as a list."""
    if v is None:
        return []
    out = []
    for m in re.findall(r'"((?:[^"\\]|\\.)*)"|([^;]+)', str(v)):
        x = (m[0] or m[1]).strip()
        if x:
            out.append(x)
    return out


def _all(c) -> list:
    return [c.preset(i) for i in range(c.size())]


def _groups(pb) -> dict[str, list[str]]:
    """Printer presets by printer, each with its nozzle sizes, 0.4 first."""
    g: dict[str, list[str]] = {}
    for p in _all(pb.printers):
        if not p.is_default and p.is_visible:
            g.setdefault(NOZZLE_RE.sub("", p.name).strip() or p.name, []).append(p.name)
    return {k: sorted(v, key=lambda n: ("0.4" not in n, n)) for k, v in sorted(g.items())}


def _pk(s: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower().replace("carbon", "c"))


def _guess(p: dict, groups: dict) -> str:
    if p.get("orca"):
        for k, names in groups.items():
            if p["orca"] in names:
                return k
    toks = [_pk(t) for t in re.split(r"[\s\-_/]+", p.get("name") or "") if re.search(r"\d", t)]
    hits = [k for k in groups if toks and all(t in _pk(k) for t in toks)]
    return min(hits, key=len) if hits else ""


def _pdir(pb) -> Path:
    root = DATA_DIR.parent / "user"
    for c in (pb.filaments, pb.printers, pb.prints):
        for p in _all(c):
            if p.is_system or p.is_default:
                continue
            try:
                parts = Path(p.file or "").resolve().relative_to(root.resolve()).parts
            except (ValueError, OSError):
                continue
            if len(parts) > 1 and not parts[0].startswith("_"):
                return root / parts[0] / "_local" / PRESET_ID
    return root / "default" / "_local" / PRESET_ID


_pfold: dict = {"d": None}


def _pfind(first: Path) -> Path:
    """The bundle folder in OrcaSlicer's active user folder, checked with list_ids when it can be."""
    if _pfold["d"]:
        return _pfold["d"]
    ids = getattr(getattr(getattr(getattr(orca, "host", None), "preset", None), "bundles", None), "list_ids", None)
    if not callable(ids):
        return first
    root = DATA_DIR.parent / "user"
    try:
        dirs = sorted((x for x in root.iterdir() if x.is_dir() and x.name[:1] not in "_."),
                      key=lambda x: -x.stat().st_mtime)
    except OSError:
        dirs = []
    seen, cands = set(), []
    for d in [first] + [x / "_local" / PRESET_ID for x in dirs] + [root / "default" / "_local" / PRESET_ID]:
        if str(d) not in seen:
            seen.add(str(d))
            cands.append(d)
    meta = json.dumps({"id": PRESET_ID, "name": PLUGIN_NAME, "version": PLUGIN_VERSION})
    for d in cands:
        made = not d.is_dir()
        try:
            _write(d / "bundle_metadata.json", meta)
            ok = PRESET_ID in (ids() or [])
        except Exception as exc:
            log.warning("Couldn't check preset folder %s: %s", d, exc)
            ok = False
        if ok:
            log.info("OrcaSlicer reads presets from %s", d.parent.parent.name)
            _pfold["d"] = d
            return d
        if made:
            shutil.rmtree(d, ignore_errors=True)
    log.warning("OrcaSlicer didn't list Spoolio's bundle in any user folder; using %s", first.parent.parent.name)
    return first


def _perr(exc: Exception) -> str:
    """A reload refusal from OrcaSlicer, in words the user can act on."""
    m = str(exc)
    if "depends on it:" in m:
        return (f"OrcaSlicer preset \"{m.split('depends on it:', 1)[1].strip()}\" is based on a Spoolio preset. "
                "Delete it, or save it without that parent, then select Sync Now.")
    if "modified" in m:
        return "Save or discard your unsaved preset edits in OrcaSlicer, then select Sync Now."
    if "invalid preset" in m:
        return "OrcaSlicer rejected one of Spoolio's presets. Check the base presets for each printer, then select Sync Now."
    if "does not exist" in m:
        return "Spoolio couldn't find OrcaSlicer's user preset folder. Restart OrcaSlicer, then select Sync Now."
    if "not initialized" in m or "FFF printer" in m:
        return "Select a filament printer and its presets in OrcaSlicer, then select Sync Now."
    return f"OrcaSlicer didn't load the presets: {m}"


def _bases(pb) -> list[dict]:
    if _snap["bn"] == pb.filaments.size():
        return _snap["bases"]
    out = []
    for p in _all(pb.filaments):
        if not p.is_system or p.is_default or p.name.startswith("fdm_"):
            continue
        t = _strs(p.config_value("filament_type"))
        v = _strs(p.config_value("filament_vendor"))
        out.append({"n": p.name, "t": t[0].upper() if t else "", "v": v[0].lower() if v else "",
                    "cp": set(_strs(p.config_value("compatible_printers")))})
    return out


# Workers read this copy, never OrcaSlicer's live presets, which its own thread moves.
_snap: dict = {"ok": False, "groups": {}, "bases": [], "dir": None, "vals": {}, "want": set(), "nz": {}, "ext": {}, "par": {}, "bn": -1}


def _skeys() -> set:
    keys = {t[3] for t in TUNE} | {"filament_extruder_variant"} | set(_snap["want"])
    c = parse_presets(cfg().get("presets"))
    if c["sync"]["on"]:
        for sp in _spool_cache["spools"]:
            for h in (sp, sp.get("filament")) if isinstance(sp, dict) else ():
                if isinstance(h, dict):
                    keys.update(k for m in _os(h.get("extra")).values() for k in m)
    if c["extra_map"]:
        for sp in _spool_cache["spools"]:
            for h in (sp, sp.get("filament")) if isinstance(sp, dict) else ():
                if isinstance(h, dict) and isinstance(h.get("extra"), dict):
                    keys.update(str(k) for k in h["extra"])
    return keys - PRESET_RESERVED_KEYS


def _read_vals(pb, name: str, keys: list[str], have: dict) -> None:
    p = pb.filaments.find_preset(name) if keys else None
    for k in keys:
        try:
            have[k] = p.config_value(k) if p else None
        except Exception:
            have[k] = None


def psnap() -> None:
    """Run on OrcaSlicer's own thread only (on_message)."""
    api = _papi()
    if not api:
        _snap["ok"] = False
        return
    try:
        pb = api[0]
        bases = _bases(pb)
        keys = _skeys()
        vals = _snap["vals"]
        for b in bases:
            have = vals.setdefault(b["n"], {})
            _read_vals(pb, b["n"], [k for k in keys if k not in have], have)
        groups = _groups(pb)
        _snap.update(ok=True, groups=groups, bases=bases, dir=_pdir(pb), want=set(), nz=_pnz(pb, groups), ext=_pext(pb, groups), par=_ppar(pb),
                     bn=pb.filaments.size())
    except Exception:
        log.exception("Couldn't read OrcaSlicer's presets")


_snapped = threading.Event()


def _ask_snap() -> bool:
    """From a worker: has the page call back on OrcaSlicer's thread, where psnap can read what's missing."""
    page = _plate["page"]
    if page is None:
        return False
    _snapped.clear()
    page.post_message({"type": "ps_poke"})
    return _snapped.wait(5)


def _ppar(pb) -> dict:
    """User printer presets -> the system printer they inherit, which OrcaSlicer also matches compatible_printers against."""
    out = {}
    for p in _all(pb.printers):
        if p.is_system or p.is_default:
            continue
        try:
            par = _strs(p.config_value("inherits"))
        except Exception:
            par = []
        if par:
            out[p.name] = par[0]
    return out


def _nzn(v: object) -> str:
    """ "Direct Drive High Flow" -> "High Flow"."""
    return re.sub(r"^\s*(Direct Drive|Bowden)\s*", "", str(v or "")).strip()


def _nzs(v: object) -> list[str]:
    """The nozzle types in an OrcaSlicer list, with the extruder type kept when there are both."""
    xs = [x for x in _cells(v) if x]
    return xs if _mixed(xs) else [_nzn(x) for x in xs]


def _mixed(vnt: object) -> bool:
    """True for a printer or filament with both a direct drive and a Bowden extruder."""
    return all(any(str(x).startswith(e) for x in vnt or []) for e in EXTS)


def _pnz(pb, groups: dict) -> dict:
    """Each printer's nozzle types, from its printer preset."""
    out = {}
    for g, names in groups.items():
        p = pb.printers.find_preset(names[0]) if names else None
        try:
            v = [_nzn(x) for x in _cells(p.config_value("printer_extruder_variant")) if x] if p else []
        except Exception:
            v = []
        out[g] = [n for n in NZ_ORDER if n in v] + [n for n in dict.fromkeys(v) if n not in NZ_ORDER]
    return out


def _pext(pb, groups: dict) -> dict:
    """{group: {the printer's own extruder number: "Direct Drive" or "Bowden"}} for printers with both."""
    out = {}
    for g, names in groups.items():
        p = pb.printers.find_preset(names[0]) if names else None
        try:
            if not p or not _mixed(_cells(p.config_value("printer_extruder_variant"))):
                continue
            ty = _cells(p.config_value("extruder_type"))
            pem = [_int(x) for x in _cells(p.config_value("physical_extruder_map"))]
        except Exception:
            ty, pem = [], []
        out[g] = dict(zip(pem, ty)) if len(pem) == len(ty) else {}
    return out


def _bval(base: str, key: str):
    have = _snap["vals"].get(base) or {}
    if key not in have:
        _snap["want"].add(key)
        return None
    return have[key]


def _mkey(m: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", m.upper())


def _mtype(mat: object, types: set, sfx: bool = False) -> str:
    """The OrcaSlicer filament type for a Spoolman material: PLA+ is PLA, and with sfx PLA Silk or PETG-HS too."""
    m = " ".join(str(mat or "").upper().split())
    if not m or m in types:
        return m
    if support_type(m) in types:
        return support_type(m)
    keys = {_mkey(t): t for t in sorted(types, key=len)}
    parts = re.split(r"[^A-Z0-9]+", m) if sfx else [m]
    for i in range(len(parts), 0, -1):
        t = keys.get(_mkey("".join(parts[:i])))
        if t:
            return t
    return m


def _same_ven(a: str, b: str) -> bool:
    """ "Bambu" and "Bambu Lab" are one brand."""
    a, b = (re.findall(r"\w+", x.lower()) for x in (a, b))
    n = min(len(a), len(b))
    return n > 0 and a[:n] == b[:n]


def _base(bases: list[dict], f: dict, names: list[str], pick: str = "", sfx: bool = False) -> str:
    mat = _mtype(f.get("material"), {b["t"] for b in bases}, sfx)
    sup = bool(support_type(f.get("material")))
    if sup and pick:
        # A support preset comes before the preset picked for the plain material.
        own = _base(bases, f, names, sfx=sfx)
        if "support" in own.lower():
            return own
    ven = str((f.get("vendor") or {}).get("name") or "")
    text = str(f.get("name") or "").lower()
    if sup:
        text += f" | {f.get('material')}".lower()
    words = {w for w in re.findall(r"[a-z+]{3,}|\bhf\b", text) if w != mat.lower()}
    par = _snap.get("par") or {}
    ns = set(names) | {par[n] for n in names if n in par}
    n04 = {n for n in ns if _nsz(n) == "0.4"}
    best, top = "", None
    for b in bases:
        if b["t"] != mat or (b["cp"] and not b["cp"] & ns):
            continue
        if pick:
            # The printer's own preset of that name before OrcaSlicer's shared one.
            if b["n"].split("@")[0].strip() == pick and (not best or b["cp"]):
                best = b["n"]
            continue
        bn = b["n"].lower()
        s = (4 if b["cp"] else 0) + (3 if _same_ven(ven, b["v"]) else 0) + ("generic" in bn) + sum(w in bn for w in words)
        if sup and "support" in bn:
            label = re.sub(r"^(bambu|generic)\s+", "", bn.split("@")[0].strip())
            s += 8 + (f"support for {mat.lower()}" in bn) + 2 * bool(re.search(rf"(?<!\w){re.escape(label)}(?![\w/])", text))
        # On a tie: one that suits the 0.4 nozzle, then a plain one over another brand's or a special one.
        k = (s, not b["cp"] or bool(b["cp"] & n04), "generic" in bn or "basic" in bn, -len(bn))
        if top is None or k > top:
            best, top = b["n"], k
    return best or (_base(bases, f, names, sfx=sfx) if pick else "")


def _size_bases(bases: list[dict], f: dict, nz: list[str], pick: str, sfx: bool, base: str) -> tuple[dict, dict]:
    """Printer presets and base preset by nozzle size; no bases when there's only one size."""
    bk: dict = {}
    for x in nz:
        bk.setdefault(_nsz(x), []).append(x)
    return bk, {sz: _base(bases, f, cp, pick, sfx) or base for sz, cp in bk.items()} if len(bk) > 1 else {}


def set_values(f: dict) -> dict:
    """What a filament's base presets hold for each setting in Edit Spool. On OrcaSlicer's own thread only."""
    api = _papi()
    if not api or not _snap["ok"]:
        return {"vals": {}, "map": {}, "pvals": {}, "pmap": {}, "proc": {}}
    c = parse_presets(cfg().get("presets"))
    bases, vals, pmap, prm = _snap["bases"], {}, {}, {}
    pick = c["bases"].get(_mtype(f.get("material"), {b["t"] for b in bases}, c["sfx"]), "") if c["base"] == "pick" else ""
    for p in printers_cfg():
        x = c["printers"].get(p["id"], {})
        nz = _snap["groups"].get(x.get("group")) if x.get("on") else None
        base = _base(bases, f, nz, pick, c["sfx"]) if nz else ""
        if not base:
            continue
        bk, bs = _size_bases(bases, f, nz, pick, c["sfx"], base)
        pmap[p["name"]] = bs or dict.fromkeys(bk, base)
        prm[p["name"]] = {sz: cp[0] for sz, cp in bk.items()}
    for b in {b for m in pmap.values() for b in m.values()}:
        have = _snap["vals"].setdefault(b, {})
        _read_vals(api[0], b, [s["k"] for s in SETS if s["k"] not in have], have)
        vals[b] = {s["k"]: str(have[s["k"]]) for s in SETS if have.get(s["k"]) is not None}
    return {"vals": vals, "map": pmap, "pvals": _printer_vals(api[0], prm), "pmap": prm, "proc": _proc_vals(api[0])}


def _printer_vals(pb, prm: dict) -> dict:
    """What the printer presets hold for the settings a filament can override. prm is edited to use the
    selected printer preset where it's one of these."""
    keys = [s["k"] for s in SETS if s["p"] == "Setting Overrides" and s["g"] != "Ironing"]
    try:
        sel = pb.printers.selected_preset_name()
        par = _ppar(pb).get(sel, sel)
    except Exception:
        sel = par = ""
    out: dict = {}
    for m in prm.values():
        for sz, n in m.items():
            if _nsz(sel) == sz and par == n:
                m[sz] = n = sel
            if n in out:
                continue
            try:
                p = pb.printers.find_preset(n)
                got = {k: p.config_value(k.removeprefix("filament_")) for k in keys} if p else {}
            except Exception:
                got = {}
            out[n] = {k: str(v) for k, v in got.items() if v is not None}
    return out


def _proc_vals(pb) -> dict:
    """The selected process preset's ironing values, which an ironing override replaces."""
    try:
        p = pb.prints.edited_preset()
        got = {s["k"]: p.config_value(s["k"].removeprefix("filament_")) for s in SETS if s["g"] == "Ironing"}
    except Exception:
        return {}
    return {k: str(v) for k, v in got.items() if v is not None}


def _kg_cost(sp: dict, f: dict):
    for price, w in ((sp.get("price"), sp.get("initial_weight")), (f.get("price"), f.get("weight"))):
        p, g = _num_or(price), _num_or(w)
        if p and g:
            return round(p / g * 1000, 2)
    return None


PNAME = "{name} @ {printer}"
PTOKS = ("brand", "material", "name", "spool", "printer")
PSEP = re.compile(r"[\s\-–—_·|,/@:+]*")


def _dec(v):
    """A Spoolman extra value, JSON-decoded up to twice."""
    for _ in range(2):
        if not isinstance(v, str):
            break
        try:
            v = json.loads(v)
        except ValueError:
            break
    return v


def _xtext(ex: object, key: str) -> str:
    """A Spoolman extra field as text for a preset name, matching its key in any case."""
    if not isinstance(ex, dict):
        return ""
    raw = next((x for k, x in ex.items() if str(k).lower() == key), None)
    v = _dec(raw)
    if isinstance(v, bool) or v is None or isinstance(v, dict):
        return ""
    if isinstance(v, float) and not math.isfinite(v):
        # Text such as "Infinity" reads as a number; it stays the text it was.
        v = str(raw).strip('"')
    elif isinstance(v, float) and v == int(v):
        v = int(v)
    if isinstance(v, list):
        return ", ".join(str(x).strip() for x in v if isinstance(x, (str, int, float)) and str(x).strip())
    return " ".join(str(v).split())


def _pfill(pat: str, f: dict, sp: dict, name: str, pr: str) -> str:
    """A preset name from the user's pattern, dropping empty parts with the separator before them.
    Any other {key} is a Spoolman extra field, from the spool first, then the filament."""
    v = {"brand": str((f.get("vendor") or {}).get("name") or "").strip(), "material": str(f.get("material") or "").strip(),
         "name": name, "spool": f"#{sp.get('id')}" if sp.get("id") is not None else "", "printer": pr}
    bits = re.split(r"(\{\w+\})", pat)
    out = []
    for i, b in enumerate(bits):
        if i % 2 == 0:
            out.append(b)
            continue
        k = b[1:-1].lower()
        x = v[k] if k in v else _xtext(sp.get("extra"), k) or _xtext(f.get("extra"), k)
        if x:
            out.append(x)
        elif out and PSEP.fullmatch(out[-1]) and len(out) > 1:
            out.pop()
        elif i + 1 < len(bits) and PSEP.fullmatch(bits[i + 1]):
            bits[i + 1] = ""
    return "".join(out)


def _pname(name: str) -> str:
    """OrcaSlicer names presets after their file."""
    n = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\x00-\x1f]', "-", name)).strip(" .")
    return n or "Filament"


def _bbl(name: str, on: bool) -> str:
    """OrcaSlicer's sidebar swaps a leading "Bambu" for the Bambu logo."""
    if not on:
        return name
    m = re.match(r"bambu(\s+lab)?\b\s*", name, re.I)
    return ("Bambu " + (name[m.end():] if m else name)).rstrip()


def _in_use(spools: list) -> dict[str, set]:
    """Spool id to the printers it's loaded in, from the Printer tab and Live Link's RFID trays."""
    out: dict[str, set] = {}
    for p in printers_cfg():
        for u in p["units"]:
            for x in u["slots"]:
                if x:
                    out.setdefault(str(x), set()).add(p["id"])
    tags = {t: str(sp.get("id")) for sp in spools if isinstance(sp, dict) for t in spool_tags(sp)}
    if tags:
        with _live_lock:
            for st in _live["printers"].values():
                if st.get("kind") == "net":
                    continue
                trays = [t for u in st["units"].values() for t in u.values()] + ([st["ext"]] if st["ext"] else [])
                for t in trays:
                    for i in _tag_ids(t.get("tray_uuid")):
                        if i in tags and st.get("link"):
                            out.setdefault(tags[i], set()).add(st["link"])
    return out


def build_presets(c: dict, spools: list, only: str = "",
                  skipped: list | None = None) -> list[dict]:
    """The presets for the ticked printers: one per filament, or per spool."""
    groups = _snap["groups"]
    ons = [p for p in printers_cfg() if c["printers"].get(p["id"], {}).get("on") and c["printers"][p["id"]]["group"] in groups]
    prs = [(p, c["printers"][p["id"]]["group"], groups[c["printers"][p["id"]]["group"]]) for p in ons if not only or p["id"] == only]
    pat = c.get("name") or PNAME

    def has(k):
        return "{" + k + "}" in pat.lower()

    tail = len(ons) > 1 and not has("printer")
    sv = c["per"] == "spool"
    live = [sp for sp in spools if isinstance(sp, dict) and isinstance(sp.get("filament"), dict)
            and not sp.get("archived") and (_num_or(sp.get("remaining_weight"), 1) or 0) > 0]
    picks: dict = {}
    loaded = _in_use(live)
    want: dict = {}
    for sp in sorted(live, key=lambda x: x.get("id") or 0):
        key = sp["id"] if c["per"] == "spool" else sp["filament"].get("id")
        picks.setdefault(key, sp)
        w = set(c["use"].get(str(sp["id"])) or []) or loaded.get(str(sp["id"]))
        if w:
            want.setdefault(key, set()).update(w)
    names: dict = {}
    raw = {}
    for sp in picks.values():
        f = sp["filament"]
        n = raw[id(sp)] = str(f.get("name") or f.get("material") or "Filament").strip()
        names.setdefault(_pfill(pat, f, sp if sv else {}, n, "").casefold(), []).append(sp)
    label = {}
    for sps in names.values():
        for sp in sps:
            f = sp["filament"]
            x = raw[id(sp)]
            if len(sps) > 1 and c["per"] == "filament":
                vn = (f.get("vendor") or {}).get("name")
                x = f"{x} ({vn})" if vn and not has("brand") and \
                    sum((s["filament"].get("vendor") or {}).get("name") == vn for s in sps) == 1 else f"{x} #{f.get('id')}"
            label[id(sp)] = f"{x} #{sp['id']}" if c["per"] == "spool" and not has("spool") else x
    bases = _snap["bases"] if prs else []
    types = {b["t"] for b in bases}
    bbl = {b["n"] for b in bases if b["v"] == "bambu lab" or b["n"].startswith("Bambu ")}
    out = []
    used: set = set()
    matched: set = set()
    unmatched: dict = {}
    for p, g, nz in prs:
        for key, sp in picks.items():
            if key in want and p["id"] not in want[key]:
                continue
            f = sp["filament"]
            lb = label[id(sp)]
            pick = c["bases"].get(_mtype(f.get("material"), types, c["sfx"]), "") if c["base"] == "pick" else ""
            base = _base(bases, f, nz, pick, c["sfx"])
            if not base:
                if skipped is not None:
                    unmatched.setdefault(key, {
                        "name": label[id(sp)],
                        "mat": str(f.get("material") or "").strip() or "(none)",
                        "fid": f.get("id"),
                        "sid": sp.get("id"),
                    })
                continue
            osm = _os_of(sp, c["per"], c)
            pns = {p["name"].casefold(), g.casefold()}
            # One preset per nozzle size when the sizes have their own base presets or saved values.
            bk, bs = _size_bases(bases, f, nz, pick, c["sfx"], base)
            split = len(set(bs.values())) > 1 or bool(bs and _os_sizes(osm, pns) & set(bk))
            parts = list(bk.items()) if split else [(next(iter(bk)) if len(bk) == 1 else "", nz)]
            base0 = base
            for sz, cp in parts:
                base = bs[sz] if split else base0
                # Without {name} in the pattern, what tells presets apart goes on the end.
                ex = "" if has("name") else lb[len(raw[id(sp)]):]
                sfx = ex + (f" @ {p['name']}" if tail else "") + (f" ({sz} nozzle)" if split and sz else "")
                bb = base0 in bbl or base in bbl
                name = _bbl(_pname(_pfill(pat, f, sp if sv else {}, lb, p["name"]) + sfx), bb)
                n = 1
                while name.casefold() in used:
                    n += 1
                    name = _bbl(_pname(_pfill(pat, f, sp if sv else {}, f"{lb} ({n})", p["name"]) + ("" if has("name") else f" ({n})") + sfx), bb)
                matched.add(key)
                used.add(name.casefold())
                d = {"type": "filament", "name": name, "from": "User", "version": PLUGIN_VERSION, "instantiation": "true",
                     "inherits": base,
                     "filament_settings_id": [name], "compatible_printers": cp, "compatible_printers_condition": ""}
                tk = c["take"]
                hx = _vivid_hex(f)
                if hx and tk["colour"]:
                    d["default_filament_colour"] = ["#" + hx.upper()]
                ven = (f.get("vendor") or {}).get("name")
                if ven:
                    d["filament_vendor"] = [ven]
                for k, keys, on in (("settings_extruder_temp", ("nozzle_temperature", "nozzle_temperature_initial_layer"), tk["temps"]),
                                    ("settings_bed_temp", BED_KEYS, tk["temps"]),
                                    ("density", ("filament_density",), tk["dens"]), ("diameter", ("filament_diameter",), tk["dens"])):
                    v = _num_or(f.get(k))
                    if v and on:
                        d.update({x: [str(v)] for x in keys})
                cost = _kg_cost(sp, f) if tk["cost"] else None
                if cost:
                    d["filament_cost"] = [str(cost)]
                own = _town(c)
                extra_applied = _apply_orca_extras(d, sp, f, c["per"], base, own) if c["extra_map"] else {}
                raw_vnt = _strs(_bval(base, "filament_extruder_variant"))
                vnt = _nzs(";".join(raw_vnt))
                # Without this list OrcaSlicer keeps only the first value of each per-nozzle setting.
                if len(vnt) > 1:
                    d["filament_extruder_variant"] = raw_vnt
                osv = _apply_os(d, osm, pns, sz, base, set(), vnt)
                out.append({"file": name + ".json", "json": d, "spool": sp, "printer": p, "cost": cost,
                            "extra": extra_applied, "os": osv, "size": sz, "pns": sorted(pns), "vnt": vnt})
    if skipped is not None:
        skipped.extend(v for k, v in unmatched.items() if k not in matched)
    return out


def presets_sync(spools: list | None = None, force: bool = False) -> dict:
    """Writes Spoolio's local preset bundle and asks OrcaSlicer to reload it when anything changed."""
    # Sync Now waits for a running sync.
    if not (_psync.acquire(timeout=60) if force else _psync.acquire(blocking=False)):
        return dict(_pst)
    try:
        for _ in range(4):
            if _psync_once(spools, force):
                break
        return dict(_pst)
    except Exception as exc:
        log.exception("Preset sync failed")
        _pst.update(err=f"Preset sync failed: {exc}")
        return dict(_pst)
    finally:
        _psync.release()


_ptxt: dict = {}


def _ptext(p: Path) -> str:
    st = p.stat()
    k = (st.st_mtime_ns, st.st_size, st.st_ino)
    m = _ptxt.get(p)
    if not m or m[0] != k:
        m = _ptxt[p] = (k, p.read_text(encoding="utf-8"))
    return m[1]


def _psync_once(spools: list | None, force: bool) -> bool:
    """One sync; False when it's worth another go: OrcaSlicer's user folder moved, or its missing values came in."""
    c = parse_presets(cfg().get("presets"))
    reload = _reload()
    if not reload or not _snap["ok"]:
        if c["on"] and not reload:
            _pst.update(err="This version of OrcaSlicer can't add presets.")
        _pst["skipped"] = []
        _post_preset_warn([], c["per"])
        return True
    d = _pfind(_snap["dir"]) if c["on"] else (_pfold["d"] or _snap["dir"])
    fd = d / "filament"
    if not c["on"] and not fd.is_dir():
        _pst["skipped"] = []
        _post_preset_warn([], c["per"])
        return True
    files = {}
    skipped: list[dict] = []
    if c["on"] and source() == "spoolman":
        if spools is None:
            url = cfg().get("spoolman_url", "")
            if force or _spool_cache["url"] != url:
                res = get_spools(url)
                if not res.get("ok"):
                    _pst.update(err=res.get("error") or "Could not reach Spoolman.")
                    return True
                spools = res["spools"]
            else:
                spools = _spool_cache["spools"]
        es = build_presets(c, spools, skipped=skipped)
        if _snap["want"]:
            log.info("Preset sync waits for OrcaSlicer's values of %s", ", ".join(sorted(_snap["want"])))
            return not _ask_snap()
        files = {e["file"]: json.dumps(e["json"], indent=2) + "\n" for e in es}
        _pmap.clear()
        _pmap.update({e["json"]["name"]: e for e in es})
        if skipped and skipped != _pst.get("skipped"):
            names = ", ".join(f"{x['name']} ({x['mat']})" for x in skipped)
            log.warning("Skipped %d OrcaSlicer preset(s) with no matching base material: %s",
                        len(skipped), names)
    _pst["skipped"] = skipped
    _post_preset_warn(skipped, c["per"])
    old = {p.name: _ptext(p) for p in fd.glob("*.json")} if fd.is_dir() else {}
    if files == old and not force and not _pst["err"]:
        return True
    _write(d / "bundle_metadata.json", json.dumps({"id": PRESET_ID, "name": PLUGIN_NAME, "version": PLUGIN_VERSION}))
    for name, text in files.items():
        if old.get(name) != text:
            _write(fd / name, text)
    for name in set(old) - set(files):
        (fd / name).unlink(missing_ok=True)
    fd.mkdir(parents=True, exist_ok=True)
    try:
        reload(PRESET_ID)
    except Exception as exc:
        log.warning("OrcaSlicer didn't reload Spoolio's presets from %s: %s", d, exc)
        _pst.update(err=_perr(exc))
        if "does not exist" in str(exc) and _pfold["d"]:
            _pfold["d"] = None
            return False
        return True
    log.info("Synced %d OrcaSlicer filament presets", len(files))
    _pst.update(n=len(files), time=time.strftime("%H:%M"), err="")
    return True


def presets_info(want: object = None) -> dict:
    """What the OrcaSlicer Presets card shows, for the saved or the unsaved settings."""
    saved = parse_presets(cfg().get("presets"))
    c = parse_presets({**want, "use": saved["use"], "tune": saved["tune"]}) if isinstance(want, dict) else saved
    out = {"type": "presets_info", "cfg": c, "saved_name": saved["name"], "old": "", "miss": [],
           "api": False, "printers": [], "groups": [], "materials": [],
           "status": dict(_pst), "sample": None, "skipped": [], "skip_msg": "", "fs": fs_list(c["per"])}
    if not _snap["ok"]:
        return out
    groups = _snap["groups"]
    out["api"] = True
    out["groups"] = list(groups)
    for p in printers_cfg():
        s = c["printers"].get(p["id"])
        g = s["group"] if s and s["group"] in groups else _guess(p, groups)
        c["printers"][p["id"]] = {"on": bool(s and s["on"]), "group": g}
        out["printers"].append({"id": p["id"], "name": p["name"], "group": g, "on": bool(s and s["on"]),
                                "nozzles": groups.get(g, [])})
    url = cfg().get("spoolman_url", "")
    spools = _spool_cache["spools"] if _spool_cache["url"] == url and url else []
    types = {b["t"] for b in _snap["bases"]}
    mats = sorted({_mtype(sp["filament"].get("material"), types, c["sfx"]) for sp in spools
                   if isinstance(sp.get("filament"), dict) and sp["filament"].get("material")})
    if c["base"] == "pick" and mats:
        bases = _snap["bases"]
        for m in mats:
            opts = sorted({b["n"].split("@")[0].strip() for b in bases if b["t"] == m})
            out["materials"].append({"m": m, "opts": opts, "pick": c["bases"].get(m, "")})
    first = next((p for p in out["printers"] if p["on"] and p["group"]), None)
    if first and spools:
        skipped: list[dict] = []
        es = build_presets(c, spools, first["id"], skipped=skipped)
        if c["on"]:
            out["skipped"] = skipped
            out["skip_msg"] = _skip_msg(skipped, c["per"], c["sfx"])
        if es:
            e = es[0]
            sp = dict(e["spool"], rfid_tags=sorted(spool_tags(e["spool"])))
            j = {k: _cells(v) if k in e["os"] else v for k, v in e["json"].items()}
            sign = CUR_SIGNS.get(_cur["code"], _cur["code"] + " " if _cur["code"] else "€")
            rows = [["Colour", (j.get("default_filament_colour") or ["From Base Preset"])[0]],
                    ["Type and Vendor", ", ".join(x for x in (str(e["spool"]["filament"].get("material") or ""),
                                                              (j.get("filament_vendor") or [""])[0]) if x) or "-"],
                    ["Nozzle Temperature", _temp_row(j, "nozzle_temperature", "nozzle_temperature_initial_layer")],
                    ["Bed Temperature", _bed_temp_row(j)],
                    ["Density and Diameter", ", ".join(x for x in (
                        f"{j['filament_density'][0]} g/cm³" if "filament_density" in j else "",
                        f"{j['filament_diameter'][0]} mm" if "filament_diameter" in j else "") if x) or "From Base Preset"],
                    ["Cost", f"{sign}{e['cost']:.2f} per kg" if e["cost"] else "From Base Preset"]]
            units = {t[3]: t[4] for t in TUNE}
            for k, (sc, v) in sorted(e["os"].items(), key=lambda x: (x[0] not in units, x[0] != "pressure_advance")):
                if k not in TEMP_PREVIEW_KEYS:
                    v = " / ".join(dict.fromkeys(_cells(v))) if sc == "by nozzle" and k in units else fs_show(v)
                    rows.append([fs_label(k), f"{v} {units.get(k, '')}".strip() + ("" if sc == "*" else f" ({sc})")])
            for k, vals in (e.get("extra") or {}).items():
                if k in TEMP_PREVIEW_KEYS or k in e["os"]:
                    continue
                txt = ", ".join(fs_show(v) for v in vals)
                rows.append([fs_label(k), txt if len(txt) <= 60 else txt[:57] + "..."])
            rows.append(["Based On", j["inherits"]])
            if c["name"] != saved["name"]:
                was = build_presets({**c, "name": saved["name"]}, spools, first["id"])
                out["old"] = next((x["json"]["name"] for x in was if x["spool"] is e["spool"]), "")
            keys = {k.lower() for k in re.findall(r"\{(\w+)\}", c["name"])} - set(PTOKS)
            out["miss"] = sorted(k for k in keys if not any(
                _xtext((x["spool"] if c["per"] == "spool" else {}).get("extra"), k) or _xtext(x["spool"]["filament"].get("extra"), k)
                for x in es))
            out["sample"] = {"spool": sp, "name": j["name"], "printer": first["name"], "base": j["inherits"],
                             "colour": (j.get("default_filament_colour") or [""])[0], "rows": rows,
                             "list": [{"n": x["json"]["name"], "c": (x["json"].get("default_filament_colour") or [""])[0]}
                                      for x in es[:6]], "more": max(0, len(es) - 6)}
    return out


def _temp_row(j: dict, main_key: str, init_key: str) -> str:
    main = (j.get(main_key) or [None])[0]
    init = (j.get(init_key) or [None])[0]
    if main and init and init != main:
        return f"{main} °C (1st layer {init} °C)"
    if main:
        return f"{main} °C"
    if init:
        return f"1st layer {init} °C"
    return "From Base Preset"


def _bed_temp_row(j: dict) -> str:
    main = (j.get("hot_plate_temp") or j.get("textured_plate_temp") or [None])[0]
    init = next((v for k in ("textured_plate_temp_initial_layer", "hot_plate_temp_initial_layer")
                 if (v := (j.get(k) or [None])[0]) and v != main), None)
    if main and init:
        return f"{main} °C (1st layer {init} °C)"
    if main:
        return f"{main} °C"
    init_only = (j.get("hot_plate_temp_initial_layer")
                 or j.get("textured_plate_temp_initial_layer") or [None])[0]
    return f"1st layer {init_only} °C" if init_only else "From Base Preset"


def _extra_orca_val(raw: object) -> list[str] | None:
    """Decode a Spoolman extra value into OrcaSlicer's string-list preset format."""
    if raw is None or raw == "":
        return None
    val = raw
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return None
        try:
            val = json.loads(s)
        except ValueError:
            val = s
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return ["1" if val else "0"]
    if isinstance(val, (int, float)):
        if _fnum(val) is None:
            return None
        n = int(val) if isinstance(val, float) and val == int(val) else val
        return [str(n)]
    if isinstance(val, list):
        if any(isinstance(x, float) and _fnum(x) is None for x in val):
            return None
        items = [str(x) for x in val if x is not None and str(x) != ""]
        return items or None
    if isinstance(val, dict):
        return None
    return _unser(str(val))


def _unser(s: str) -> list[str]:
    """Text copied from OrcaSlicer's own format ("a\\nb";"c", maybe escaped once more) as plain values."""
    t = s.strip()
    while t.startswith('\\"') and t.endswith('\\"'):
        try:
            t = json.loads('"' + t + '"').strip()
        except ValueError:
            break
    if not (len(t) > 1 and t[0] == '"' and t[-1] == '"'):
        # A one-line Spoolman text box can't hold a line break, so \n typed there means one.
        return [s.replace("\\n", "\n") if "\n" not in s else s]
    q = r'"((?:[^"\\]|\\.)*)"'
    if not re.fullmatch(rf"{q}(\s*[;,]\s*{q})*", t, re.S):
        return [s]
    esc = {"n": "\n", "r": "\r", "t": "\t"}
    return [re.sub(r"\\(.)", lambda m: esc.get(m[1], m[1]), x, flags=re.S) for x in re.findall(q, t, re.S)]


def _orca_base(base: str, key: str):
    """The base preset's value for key, or None when key isn't an OrcaSlicer filament setting."""
    if not base or not key or key in PRESET_RESERVED_KEYS:
        return None
    return _bval(base, key)


def _orca_fits(base: object, val: list[str], key: str = "") -> bool:
    """False when val isn't the kind of value the setting takes, so one bad value can't spoil the bundle.
    Whole numbers for whole-number settings, digits with one dot for decimal ones."""
    b = [x.strip() for x in re.split(r"[,;]", str(base).replace('"', "")) if x.strip()]
    if key in ORCA_INT:
        rx = r"-?\d+"
    elif key in ORCA_BOOL:
        rx = r"[01]"
    elif key in ENUMS:
        return bool(val) and all(x.strip() == "nil" or x.strip() in ENUMS[key] for x in val)
    elif key in ORCA_PCT:
        rx = DEC_RX + "%?"
    elif b and not str(base).lstrip().startswith('"') and all(x == "nil" or re.fullmatch(DEC_RX, x) for x in b):
        rx = DEC_RX
    else:
        return True
    return bool(val) and all(x.strip() == "nil" or re.fullmatch(rx, x.strip()) for x in val)


def _apply_orca_extras(d: dict, sp: dict, f: dict, per: str, bp: str, own: set = frozenset()) -> dict[str, list[str]]:
    """Apply Spoolman extra fields whose keys match OrcaSlicer filament preset keys."""
    ex: dict = {}
    if isinstance(f.get("extra"), dict):
        ex.update(f["extra"])
    if per == "spool" and isinstance(sp.get("extra"), dict):
        for k, v in sp["extra"].items():
            if v not in (None, ""):
                ex[k] = v
    applied: dict[str, list[str]] = {}
    for k in sorted(ex):
        if k in own:
            continue
        if k in ("filament_id", "setting_id", "base_id"):
            log.warning("Spoolman extra field %s skipped: Spoolio sets this OrcaSlicer setting itself", k)
            continue
        base = _orca_base(bp, k)
        if base is None:
            continue
        val = _extra_orca_val(ex[k])
        if val is None:
            continue
        # "25,40,40" is one value per nozzle type.
        if len(val) == 1 and not _orca_fits(base, val, k) and _orca_fits(base, xs := _cells(val[0]), k):
            val = xs
        if not _orca_fits(base, val, k):
            log.warning("Spoolman extra field %s skipped: %r doesn't suit this OrcaSlicer setting", k, ex[k])
        else:
            d[k] = val
            applied[k] = val
    return applied


from .live.common import _live, _live_lock
from .plate import _plate
from .printers import printers_cfg
from .spoolman import CUR_SIGNS, _cur, _tag_ids, _vivid_hex, get_spools, spool_tags
from .sync_all import _apply_os, _os, _os_of, _os_sizes, fs_label, fs_list, fs_show
from .tuning import _town
