# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

from .core import (
    CACHE_SECS,
    TIMEOUT,
    _bg,
    _hex6,
    _int,
    _nsz,
    _num_or,
    _report,
    _spool_cache,
    cfg,
    cfg_edit,
    clean_url,
    err_text,
    log,
    source,
)
from .keys import NZ_KEYS, NZ_ORDER, PA_BY, PA_BYN, SZ_KEYS, TUNE, TUNE_KEYS, TUNE_OLD
from .orca_sets import SETS


def get_spools(spoolman_url: str) -> dict:
    """Return ``{"ok": True, "spools": [...]}`` or ``{"ok": False, "error": "..."}``."""
    url = f"{spoolman_url.rstrip('/')}/api/v1/spool"
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        error = f"Could not reach Spoolman at {spoolman_url} ({exc.reason})"
        _report("Spool list", error)
        return {"ok": False, "error": error}
    except Exception as exc:
        _report("Spool list", str(exc), exc_info=True)
        return {"ok": False, "error": err_text(exc)}
    if not isinstance(data, list) or not all(isinstance(sp, dict) for sp in data):
        error = f"Spoolman at {spoolman_url} sent a spool list Spoolio doesn't understand"
        _report("Spool list", error)
        return {"ok": False, "error": error}
    _report("Spool list", None)
    data = _readable(data)
    _spool_cache.update(url=spoolman_url, time=time.monotonic(), spools=data)
    return {"ok": True, "spools": data}


def _readable(spools: list[dict]) -> list[dict]:
    """Drops spools with no id or filament, as one of those would stop presets and Stats for all."""
    out = [sp for sp in spools if type(sp.get("id")) is int and isinstance(sp.get("filament"), dict)]
    for sp in out:
        if not isinstance(sp["filament"].get("vendor") or {}, dict):
            sp["filament"].pop("vendor")
    if len(out) < len(spools):
        log.warning("Skipped %d spool(s) with no id or filament", len(spools) - len(out))
    return out


def ping(spoolman_url: str) -> dict:
    """Asks Spoolman for its version, which doubles as a connection test."""
    if not spoolman_url:
        return {"ok": False, "error": "No Spoolman URL configured yet"}
    url = f"{spoolman_url.rstrip('/')}/api/v1/info"
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        error = f"Could not reach Spoolman at {spoolman_url} ({exc.reason})"
        log.warning("Connection test failed: %s", error)
        return {"ok": False, "error": error}
    except Exception as exc:
        log.exception("Connection test failed")
        return {"ok": False, "error": err_text(exc)}
    version = data.get("version", "unknown")
    log.info("Connected to Spoolman %s at %s", version, spoolman_url)
    _ver.update(url=clean_url(spoolman_url), v=str(version))
    return {"ok": True, "version": version}


def load_spools() -> dict:
    result = get_bambu_spools() if source() == "bambu" else get_spools(cfg().get("spoolman_url", ""))
    for sp in result.get("spools") or []:
        sp["rfid_tags"] = sorted(spool_tags(sp))
    return result


def spoolman_use(spool_id: int, grams: float) -> None:
    sm_req("PUT", f"spool/{int(spool_id)}/use", {"use_weight": round(grams, 1)})
    _spool_cache["time"] = 0.0


def spool_used(spool_id: int) -> float:
    return float((sm_req("GET", f"spool/{int(spool_id)}") or {}).get("used_weight") or 0)


def spool_set_used(spool_id: int, grams: float) -> None:
    sm_req("PATCH", f"spool/{int(spool_id)}", {"used_weight": grams})
    _spool_cache["time"] = 0.0


def _unanswered(exc: Exception) -> bool:
    """True when a request may have reached Spoolman although no good answer came back."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500
    return not isinstance(getattr(exc, "reason", None), (ConnectionRefusedError, socket.gaierror))


def _spoolman_error(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return f"Spoolman refused it (HTTP {exc.code})"
    if isinstance(exc, urllib.error.URLError):
        return f"Could not reach Spoolman ({exc.reason})"
    return err_text(exc)


def sm_req(method: str, path: str, body: object = None):
    url = f"{cfg()["spoolman_url"]}/api/v1/{path}"
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read()
    return json.loads(raw.decode("utf-8")) if raw else None


def _sm_err(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        try:
            msg = json.loads(exc.read().decode("utf-8")).get("message")
        except Exception:
            msg = None
        return f"Spoolman refused it: {msg}" if isinstance(msg, str) and msg else _spoolman_error(exc)
    return _spoolman_error(exc)


CUR_SIGNS = {"GBP": "£", "EUR": "€", "USD": "$"}
FIELD_TYPES = ("text", "integer", "integer_range", "float", "float_range", "datetime", "boolean", "choice")
_ext_cache: dict = {"url": "", "time": 0.0, "items": []}
_ver: dict = {"url": "", "v": ""}


def sm_version() -> str:
    url = cfg()["spoolman_url"]
    if url and (_ver["url"] != url or not _ver["v"]):
        try:
            _ver.update(url=url, v=str((sm_req("GET", "info") or {}).get("version") or ""))
        except Exception:
            return ""
    return _ver["v"] if _ver["url"] == url else ""


def _hexes(f: dict) -> list[str]:
    m = f.get("multi_color_hexes") or f.get("color_hexes") or ""
    return [h for h in map(_hex6, m if isinstance(m, list) else str(m).split(",")) if h]


def _first_hex(f: dict) -> str:
    cs, one = _hexes(f), _hex6(f.get("color_hex"))
    return cs[0] if len(cs) > 1 or (cs and not one) else one


def _vivid_hex(f: dict) -> str:
    """OrcaSlicer shows one colour per preset, so black and blue is blue."""
    def chroma(h):
        v = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
        return max(v) - min(v)
    cs = _hexes(f)
    top = max(cs, key=chroma) if len(cs) > 1 else ""
    return top if top and chroma(top) >= 32 else _first_hex(f)


def _fil(f: dict) -> dict:
    return {"id": f.get("id"), "v": (f.get("vendor") or {}).get("name") or "", "n": f.get("name") or "",
            "m": f.get("material") or "", "c": _first_hex(f), "w": f.get("weight"), "sw": f.get("spool_weight"),
            "d": f.get("density"), "dia": f.get("diameter"), "e": f.get("settings_extruder_temp"),
            "b": f.get("settings_bed_temp"), "os": _os(f.get("extra")),
            "dd": _dry_days(f.get("extra"))}


def _dry_days(ex: object) -> int | str:
    try:
        n = int(json.loads((ex or {}).get(DRY_EVERY) or '""'))
    except (TypeError, ValueError, AttributeError):
        return ""
    return n if n > 0 else ""


def _ext(f: dict) -> dict:
    return {"x": f.get("id"), "v": f.get("manufacturer") or "", "n": f.get("name") or "", "m": f.get("material") or "",
            "c": _first_hex(f), "w": f.get("weight"), "sw": f.get("spool_weight"), "d": f.get("density"),
            "dia": f.get("diameter"), "e": f.get("extruder_temp"), "b": f.get("bed_temp")}


def editor_data() -> dict:
    """Extra field definitions, manufacturers and filaments for the spool card."""
    try:
        fields = sm_req("GET", "field/spool") or []
        vendors = sm_req("GET", "vendor") or []
        fils = sm_req("GET", "filament") or []
    except Exception as exc:
        log.warning("Spool card data failed: %s", exc)
        return {"ok": False, "error": _sm_err(exc)}
    code = spoolman_currency(cfg()["spoolman_url"])
    bad = [f"{ent}:{x.get('id')}" for ent, xs in (("filament", fils), ("spool", _spool_cache["spools"]))
           for x in xs if isinstance(x, dict) and not _os_read(x.get("extra"))[1]]
    c = parse_presets(cfg().get("presets"))
    out = []
    for f in sorted(fields, key=lambda x: (x.get("order") or 0, x.get("name") or "")):
        if isinstance(f, dict) and f.get("key") and f.get("field_type") in FIELD_TYPES \
                and f["key"] not in TUNE_KEYS | NZ_KEYS | SZ_KEYS | {OS_KEY, DRY_AT} and f["key"] not in TUNE_OLD.values() and f["key"] not in (PA_BY, PA_BYN):
            out.append({"key": f["key"], "name": f.get("name") or f["key"], "type": f["field_type"],
                        "unit": f.get("unit") or "", "choices": f.get("choices") or [],
                        "multi": bool(f.get("multi_choice"))})
    return {"ok": True, "fields": out, "cur": CUR_SIGNS.get(code, code),
            "vendors": sorted({v.get("name") for v in vendors if isinstance(v, dict) and v.get("name")}, key=str.lower),
            "filaments": [_fil(f) for f in fils if isinstance(f, dict) and not f.get("archived")], **_use_data(),
            "fsn": FS_NAMES, "sets": SETS,
            "bad": bad, "held": c["tune"]["held"] if c["tune"]["moved"] else []}


def _use_data() -> dict:
    """The printers a spool's presets can be limited to, when OrcaSlicer presets are on."""
    c = parse_presets(cfg().get("presets"))
    prs = [{"id": p["id"], "name": p["name"]} for p in printers_cfg() if c["printers"].get(p["id"], {}).get("on")]
    grp = {p["name"]: c["printers"][p["id"]].get("group") or "" for p in prs}
    pnz = {n: v for n, g in grp.items() if len(v := _snap["nz"].get(g, [])) > 1}
    psz = {n: sorted({_nsz(x) for x in _snap["groups"].get(g, [])} - {""}, key=float) for n, g in grp.items()}
    szs = {x for v in psz.values() for x in v}
    return {"use_printers": prs if c["on"] else [], "use": c["use"],
            "fs": c["on"] and c["sync"]["on"] and source() == "spoolman",
            "tune": {"per": c["per"], "printers": [p["name"] for p in prs], "pnz": pnz, "both": [n for n, g in grp.items() if g in _snap["ext"]], "legacy": bool(_tleg(c)),
                     "psz": {n: v for n, v in psz.items() if len(v) > 1},
                     "nozzles": [n for n in NZ_ORDER if any(n in v for v in pnz.values())],
                     "sizes": sorted(szs, key=float) if len(szs) > 1 else [],
                     "keys": [{"k": t[0], "key": t[3], "l": t[2], "u": t[4]} for t in TUNE]}}


def catalogue(query: object) -> dict:
    """Spoolman's own filament catalogue, searched here so any Spoolman version works."""
    url = cfg()["spoolman_url"]
    if _ext_cache["url"] != url or time.monotonic() - _ext_cache["time"] > 3600 or not _ext_cache["items"]:
        try:
            items = sm_req("GET", "external/filament") or []
        except Exception as exc:
            return {"ok": False, "error": _sm_err(exc), "items": []}
        _ext_cache.update(url=url, time=time.monotonic(), items=[_ext(f) for f in items if isinstance(f, dict)])
    words = str(query or "").lower().split()
    hits = [f for f in _ext_cache["items"] if all(w in f"{f['v']} {f['n']} {f['m']}".lower() for w in words)]
    return {"ok": True, "items": hits[:60], "more": len(hits) > 60}


def _vendor_id(name: str) -> int | None:
    name = name.strip()
    if not name:
        return None
    for v in sm_req("GET", "vendor") or []:
        if str(v.get("name") or "").strip().lower() == name.lower():
            return v["id"]
    return sm_req("POST", "vendor", {"name": name})["id"]


FIL_KEYS = {"name": "name", "material": "material", "color_hex": "color_hex", "diameter": "diameter",
            "density": "density", "ext": "settings_extruder_temp", "bed": "settings_bed_temp",
            "weight": "weight", "spool_weight": "spool_weight", "external_id": "external_id"}
FIL_NUM = ("diameter", "density", "ext", "bed", "weight", "spool_weight")
SPOOL_KEYS = ("remaining_weight", "initial_weight", "spool_weight", "location", "lot_nr", "price", "comment")


def _fil_body(f: dict) -> dict:
    body = {}
    for k, v in f.items():
        if k == "vendor":
            body["vendor_id"] = _vendor_id(str(v or ""))
        elif k in FIL_KEYS:
            if k in FIL_NUM:
                v = _num_or(v)
            elif k == "color_hex":
                v = _hex6(v) or None
            else:
                v = str(v).strip()[:256] if v not in (None, "") else None
            body[FIL_KEYS[k]] = v
    return body


def _extra_raw(sent: dict, raw: dict) -> dict:
    out = dict(raw)
    for k, v in sent.items():
        if v in ("", None, []) or (isinstance(v, list) and all(x in ("", None) for x in v)):
            if k in out:
                out[k] = None
        else:
            out[k] = json.dumps(v)
    return out


def sm_patch(path: str, body: dict):
    """PATCH; retried without nulls for Spoolman before 0.26."""
    try:
        return sm_req("PATCH", path, body)
    except urllib.error.HTTPError as exc:
        ex = body.get("extra")
        if exc.code != 422 or not isinstance(ex, dict) or None not in ex.values():
            raise
        return sm_req("PATCH", path, {**body, "extra": {k: v for k, v in ex.items() if v is not None}})


def spool_save(d: dict) -> dict:
    sid, fid, made = _int(d.get("id"), 0), _int(d.get("fid"), 0), False
    fil = d.get("fil") if isinstance(d.get("fil"), dict) else {}
    sp = d.get("spool") if isinstance(d.get("spool"), dict) else {}
    extra = d.get("extra") if isinstance(d.get("extra"), dict) else {}
    dry = d.get("dry") if isinstance(d.get("dry"), dict) else {}
    if "at" in dry:
        at = str(dry["at"] or "")[:10]
        extra[DRY_AT] = at + "T12:00:00" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", at) else ""
    try:
        if extra.get("tag"):
            _fields("spool", {"tag": ("tag", "text")})
        if extra.get(DRY_AT):
            _fields("spool", {DRY_AT: ("Last Dried", "datetime")})
        if fid <= 0:
            body = {k: v for k, v in _fil_body(fil).items() if v is not None}
            body.setdefault("density", 1.24)
            body.setdefault("diameter", 1.75)
            if not body.get("name"):
                return {"ok": False, "error": "The filament needs a name."}
            fid, made = sm_req("POST", "filament", body)["id"], True
        elif fil:
            sm_req("PATCH", f"filament/{fid}", _fil_body(fil))
        body = {}
        for k in SPOOL_KEYS:
            if k in sp:
                v = sp[k]
                body[k] = (_num_or(v) if k not in ("location", "lot_nr", "comment")
                           else str(v).strip()[:1024] if v not in (None, "") else None)
        if sid:
            raw = (sm_req("GET", f"spool/{sid}") or {}).get("extra") or {}
            if extra:
                body["extra"] = _extra_raw(extra, raw)
            if body:
                sm_patch(f"spool/{sid}", body)
        else:
            body = {k: v for k, v in body.items() if v is not None}
            body["filament_id"] = fid
            if extra:
                body["extra"] = _extra_raw(extra, {})
            sid = sm_req("POST", "spool", body)["id"]
        if "days" in dry and fid:
            n = _num_or(dry["days"])
            n = int(n) if n is not None and 0 < n < 10000 else ""
            if n:
                _fields("filament", {DRY_EVERY: ("Dry Every (Days)", "integer")})
            raw = (sm_req("GET", f"filament/{fid}") or {}).get("extra") or {}
            if n or DRY_EVERY in raw:
                sm_patch(f"filament/{fid}", {"extra": _extra_raw({DRY_EVERY: n}, raw)})
    except Exception as exc:
        log.warning("Saving a spool to Spoolman failed: %s", exc)
        return {"ok": False, "error": _sm_err(exc)}
    osd = d.get("os") if isinstance(d.get("os"), dict) else {}
    try:
        n = 0
        for ent, key, eid in (("filament", "fil", fid), ("spool", "spool", sid)):
            if isinstance(osd.get(key), dict) and eid:
                new = {sc: m for sc, x in _os({OS_KEY: json.dumps(osd[key])}).items()
                       if (m := {k: v for k, v in x.items() if v.strip()})}
                _fs_write(ent, eid, lambda m, new=new: (m.clear(), m.update(new)))
                n += 1
        if n:
            _bg(presets_sync, None, True)
    except Exception as exc:
        log.warning("Saving OrcaSlicer settings to Spoolman failed: %s", exc)
        return {"ok": False, "error": _sm_err(exc), "id": sid}
    if isinstance(d.get("use"), list):
        ids = [str(i)[:32] for i in d["use"][:8]]

        def put(s):
            c = s["presets"] = parse_presets(s.get("presets"))
            c["use"].pop(str(sid), None)
            if ids:
                c["use"][str(sid)] = ids
        cfg_edit(put)
    _spool_cache["time"] = 0.0
    log.info("Spool #%s %s in Spoolman%s", sid, "saved" if d.get("id") else "added", " (new filament)" if made else "")
    return {"ok": True, "id": sid, "made": made, "added": not d.get("id")}


def new_skip(uid: object) -> None:
    ids = _tag_ids(uid)
    if ids:
        def put(s):
            s["new_skip"] = (list(s.get("new_skip") or []) + sorted(ids))[-200:]
        cfg_edit(put)


def _tag_ids(value: object) -> set[str]:
    out = set()
    items = value if isinstance(value, list) else [value]
    for item in items:
        if isinstance(item, dict):
            item = item.get("uid") or item.get("id")
        text = str(item or "").strip()
        if text.startswith('"'):
            try:
                text = str(json.loads(text))
            except ValueError:
                pass
        text = re.sub(r"[\s:\-\"]", "", text).upper()
        if len(text) >= 8 and re.fullmatch(r"[0-9A-F]+", text) and text.strip("0"):
            out.add(text)
    return out


def spool_tags(spool: dict) -> set[str]:
    extra = spool.get("extra")
    first = _tag_ids(extra.get("tag") if isinstance(extra, dict) else None)
    if first:
        return first
    tags = _tag_ids(spool.get("tags"))
    filament = spool.get("filament")
    for holder in (spool, filament if isinstance(filament, dict) else {}):
        extra = holder.get("extra")
        for value in (extra.values() if isinstance(extra, dict) else []):
            tags |= _tag_ids(value)
    return tags


_cur = {"url": "", "code": "", "time": 0.0}


def spoolman_currency(url: str) -> str:
    """Spoolman's own currency setting, cached; EUR is Spoolman's default."""
    if _cur["url"] == url and time.monotonic() - _cur["time"] < CACHE_SECS * 5:
        return _cur["code"]
    code = "EUR"
    try:
        with urllib.request.urlopen(f"{url}/api/v1/setting/currency", timeout=TIMEOUT) as resp:
            val = json.loads(resp.read().decode("utf-8")).get("value")
        val = json.loads(val) if isinstance(val, str) and val.startswith('"') else val
        if isinstance(val, str) and re.fullmatch(r"[A-Za-z]{3}", val.strip()):
            code = val.strip().upper()
    except Exception as exc:
        log.info("Could not read the currency from Spoolman: %s", exc)
    _cur.update(url=url, code=code, time=time.monotonic())
    return code


def _fields(ent: str, want: dict) -> None:
    """Create the Spoolman extra fields {key: (name, type)} that don't exist yet."""
    have = {f.get("key") for f in sm_req("GET", f"field/{ent}") or [] if isinstance(f, dict)}
    for k, (n, t) in want.items():
        if k not in have:
            sm_req("POST", f"field/{ent}/{k}", {"name": n, "field_type": t})


from .bambu_cloud import get_bambu_spools
from .presets import _snap, parse_presets, presets_sync
from .printers import printers_cfg
from .sync_all import DRY_AT, DRY_EVERY, FS_NAMES, OS_KEY, _fs_write, _os, _os_read
from .tuning import _tleg
