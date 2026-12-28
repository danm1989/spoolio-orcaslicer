# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import json
import logging
import math
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

import orca

_SLICING = hasattr(getattr(orca, "slicing", None), "SlicingPipelineCapabilityBase")

PLUGIN_NAME = "Spoolio"
PLUGIN_VERSION = "0.19.0"

DEFAULT_SPOOLMAN_URL = "http://raspberrypi:7912"
LOW_DEFAULT = 100  # grams

FEEDBACK_URL = "https://github.com/danm1989/spoolio-orcaslicer/issues"
TRANSLATE_URL = "https://github.com/danm1989/spoolio-orcaslicer/tree/main/lang"
RELEASE_API = "https://api.github.com/repos/danm1989/spoolio-orcaslicer/releases/latest"

# webbrowser can only open a URL; it can't use the browser's default search engine.
SEARCH_URL = "https://www.google.com/search?q={query}"

SETTINGS_FILENAME = "spoolio_settings.json"
LOG_FILENAME = "spoolio.log"
LOG_MAX = 256 * 1024

TIMEOUT = 5  # seconds
MAX_QUERY = 200
REFRESH_SECS = 60
DEFAULT_MARGIN = 10  # percent
TAIL_BYTES = 192 * 1024
CACHE_SECS = 120
REPEAT_SECS = 120
COLOUR_TOLERANCE = 40
NOTICE_MAX = 400
NOTICE_DELAY = 0.4  # seconds, so the slicing thread has returned before any UI call
FONT_STACK = (
    'Roboto, -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", "Helvetica Neue", '
    'Helvetica, Arial, "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", sans-serif'
)

PLUGIN_DIR = Path(__file__).resolve().parent


def _config_root() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def _data_dir() -> Path:
    """Where settings and the log live. The plugin folder won't do, since updates reset it."""
    # Plugins live in <data folder>/orca_plugins, also for portable installs and --datadir.
    for parent in (PLUGIN_DIR, *PLUGIN_DIR.parents):
        if parent.name == "orca_plugins":
            return parent.parent / "spoolio"
    for parent in PLUGIN_DIR.parents:
        if parent.name == "OrcaSlicer":
            return parent / "spoolio"
    return _config_root() / "OrcaSlicer" / "spoolio"


def _copy_old(new: Path) -> None:
    old = _config_root() / "OrcaSlicer" / "spoolio"
    try:
        if new != old and not new.exists() and (old / SETTINGS_FILENAME).is_file():
            shutil.copytree(old, new)
    except OSError:
        pass


DATA_DIR = _data_dir()
_copy_old(DATA_DIR)
SETTINGS_FILE = DATA_DIR / SETTINGS_FILENAME
LOG_FILE = DATA_DIR / LOG_FILENAME
# Where earlier builds kept settings when OrcaSlicer's data folder wasn't found.
OLD_SETTINGS = PLUGIN_DIR / SETTINGS_FILENAME

log = logging.getLogger("spoolio")
log.setLevel(logging.INFO)
log.propagate = False
log.addHandler(logging.NullHandler())


def setup_log(path: Path | None = None) -> None:
    if any(isinstance(h, RotatingFileHandler) for h in log.handlers):
        return
    path = path or LOG_FILE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=LOG_MAX, backupCount=1, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)


# Started at import so anything that goes wrong while the plugin loads is captured.
setup_log()
log.info("%s %s imported", PLUGIN_NAME, PLUGIN_VERSION)


_reported = {}
_spool_cache = {"url": "", "time": 0.0, "spools": []}


def _report(key: str, error: str | None, exc_info: bool = False) -> None:
    """Log a failure once, then its recovery, so the periodic refresh can't flood the log."""
    if error is None:
        if _reported.pop(key, None) is not None:
            log.info("%s recovered", key)
    elif _reported.get(key) != error:
        _reported[key] = error
        log.warning("%s failed: %s", key, error, exc_info=exc_info)


def _bg(fn, *args) -> None:
    def run():
        try:
            fn(*args)
        except Exception:
            log.exception("Background task %s failed", getattr(fn, "__name__", "?"))
    threading.Thread(target=run, daemon=True).start()


_cfg_lock = threading.RLock()
_wlock = threading.Lock()


def _write(path: Path, text: str, private: bool = False) -> None:
    # Written beside the file, then swapped in, so a crash can't leave it half-written.
    # Opened by name, not os.fdopen: OrcaSlicer's permission check can't see a path behind a bare fd.
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    mode = 0o600 if private else 0o666
    with _wlock:
        with open(tmp, "w", encoding="utf-8", opener=lambda p, f: os.open(p, f, mode)) as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        if private:
            os.chmod(tmp, 0o600)
        for i in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if i == 4:
                    raise
                time.sleep(0.1)


def _read_text(path: Path) -> str:
    # Windows refuses to open a file for a moment while something else holds it.
    for _ in range(4):
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:
            time.sleep(0.1)
    return path.read_text(encoding="utf-8")


def _read(path: Path):
    try:
        return json.loads(_read_text(path))
    except ValueError:
        bad = path.with_name(path.name + ".bad")
        log.warning("%s is unreadable, moved to %s", path, bad.name)
        try:
            os.replace(path, bad)
        except OSError:
            pass
        raise


_rmemo: dict = {}


def _read_c(path: Path):
    st = path.stat()
    k = (st.st_mtime_ns, st.st_size, st.st_ino)
    m = _rmemo.get(path)
    if m and m[0] == k:
        return m[1]
    v = _read(path)
    _rmemo[path] = (k, v)
    return v


def _load(path: Path, default, rd=_read):
    """The file's contents, or default. With rd=_read an OSError is raised instead, so a caller
    that saves the result back can't overwrite the file with the default."""
    try:
        return rd(path)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as exc:
        if rd is _read and isinstance(exc, OSError):
            raise
        log.exception("Could not read %s", path)
        return default


def _save(path: Path, data, private: bool = False) -> bool:
    try:
        _write(path, json.dumps(data), private)
    except OSError:
        log.exception("Could not write %s", path)
        return False
    return True


def cfg(fresh: bool = False) -> dict:
    defaults = {
        "spoolman_url": "",
        "spool_source": "spoolman",
        "low_stock_grams": LOW_DEFAULT,
        "plate_check": True,
        "plate_margin_percent": DEFAULT_MARGIN,
        "weight_display": "both",
        "show_cart": False,
        "spool_columns": 1,
        "progress": {},
        "stats": {},
    }
    for path in (SETTINGS_FILE, OLD_SETTINGS):
        try:
            out = {**defaults, **(_read if fresh else _read_c)(path)}
        except FileNotFoundError:
            continue
        except OSError:
            if fresh:
                raise
            continue
        except ValueError:
            continue
        # No trailing slash, so cache lookups match.
        out["spoolman_url"] = clean_url(out["spoolman_url"]) if isinstance(out["spoolman_url"], str) else ""
        return out
    return defaults


_SUP = "(PLA|PETG|PET|PAHT|PA6|PA|ABS|ASA|PC|TPU)"
SUP_RX = re.compile(rf"SUPPORT (?:FOR )?{_SUP}(?: ?[/-] ?{_SUP})*|{_SUP}(?: ?[/-] ?{_SUP})*[ -]SUPPORT|{_SUP}-S")


def support_type(mat: object) -> str:
    """What a support material is made of: "Support for PLA", "PLA Support" and "PLA-S" are PLA."""
    m = SUP_RX.fullmatch(" ".join(str(mat or "").upper().split()))
    return next(g for g in m.groups() if g) if m else ""


def parse_low(value: object) -> float:
    try:
        grams = float(value)
    except (TypeError, ValueError):
        return LOW_DEFAULT
    if grams < 0:
        return LOW_DEFAULT
    return int(grams) if grams == int(grams) else grams


def parse_margin(value: object) -> int:
    try:
        return min(50, max(0, round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_MARGIN


def parse_flag(value: object, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "on", "yes")
    return bool(value)


def parse_weights(value: object) -> str:
    return value if value in ("grams", "percent", "both") else "both"


def weight_mode() -> str:
    return parse_weights(cfg().get("weight_display"))


def cart_on() -> bool:
    return parse_flag(cfg().get("show_cart"), default=False)


def parse_columns(value: object) -> int:
    return 2 if value in (2, "2") else 1


def spool_columns() -> int:
    return parse_columns(cfg().get("spool_columns"))


def parse_progress(value: object) -> dict:
    v = value if isinstance(value, dict) else {}
    return {"on": parse_flag(v.get("on")), "finish": parse_flag(v.get("finish")),
            "slot": parse_flag(v.get("slot")), "idle": "hide" if v.get("idle") == "hide" else "line"}


def progress_settings() -> dict:
    return parse_progress(cfg().get("progress"))


CURRENCIES = ("spoolman", "gbp", "eur", "usd")


def parse_stats(value: object) -> dict:
    v = value if isinstance(value, dict) else {}
    return {"on": parse_flag(v.get("on")), "cur": v.get("cur") if v.get("cur") in CURRENCIES else "spoolman"}


def stats_settings() -> dict:
    return parse_stats(cfg().get("stats"))


FONTS = ("def", "sans", "wide", "serif", "mono")
SIZES = (90, 100, 110, 120)


THEMES = {
    "light": {"accent": "#00897b", "accentFg": "#ffffff", "bg": "#f3f4f6", "card": "#ffffff", "border": "#d8dbe0",
              "fg": "#1f2328", "muted": "#626a74", "radius": 14},
    "dark": {"accent": "#009688", "accentFg": "#ffffff", "bg": "#2b2b2e", "card": "#333336", "border": "#45454a",
             "fg": "#e8e8e8", "muted": "#9a9a9e", "radius": 14},
}
SHOW = ("tag", "mat", "hex", "dia", "loc", "rfid", "cart", "hover")
LOOK_PICKS = {"theme": ("dark", "light", "custom"), "density": ("comfy", "compact", "spacious"),
              "cols": ("1", "2", "auto"), "swatch": ("circle", "spool", "square", "pill"),
              "units": ("g", "kg"), "wfmt": ("both", "w", "pct"),
              "logo": ("theme", "original", "coral", "gold", "ocean", "violet", "rose", "graphite", "rainbow")}
WFMT = {"grams": "w", "percent": "pct", "both": "both"}


def parse_look(value: object, legacy: dict | None = None) -> dict:
    """Appearance settings; columns and weight display fall back to the older General settings."""
    v = value if isinstance(value, dict) else {}
    old = legacy or {}
    size = _num_or(v.get("size"), 100)
    size = {115: 110, 130: 120}.get(size, size)
    out = {"font": v.get("font") if v.get("font") in FONTS else "def", "size": size if size in SIZES else 100}
    dflt = {"cols": "2" if old.get("spool_columns") in (2, "2") else "1",
            "wfmt": WFMT.get(old.get("weight_display"), "both")}
    for k, opts in LOOK_PICKS.items():
        x = str(v.get(k)) if v.get(k) is not None else None
        out[k] = x if x in opts else dflt.get(k, opts[0])
    c = v.get("custom") if isinstance(v.get("custom"), dict) else {}
    out["custom"] = {k: (str(c[k]).lower() if re.fullmatch(r"#[0-9A-Fa-f]{6}", str(c.get(k))) else d)
                     for k, d in THEMES["dark"].items() if k != "radius"}
    out["custom"]["radius"] = c.get("radius") if c.get("radius") in (4, 10, 14, 20) else 14
    s = v.get("show") if isinstance(v.get("show"), dict) else {}
    out["show"] = {k: parse_flag(s.get(k), default=k != "loc") for k in SHOW}
    out["motion"] = parse_flag(v.get("motion"), default=False)
    out["cb"] = parse_flag(v.get("cb"), default=False)
    lang = v.get("lang")
    out["lang"] = lang if isinstance(lang, str) and re.fullmatch(r"orca|[a-z]{2,3}(_[A-Za-z]{2,4})?", lang) else "en"
    return out


# Bundled with the wheel; a source checkout reads the repo's lang/.
LANG_DIR = next((d for d in (PLUGIN_DIR / "lang", PLUGIN_DIR.parent.parent / "lang") if d.is_dir()), PLUGIN_DIR / "lang")


def langs() -> dict:
    """English text -> translation, per language code. Files in <data>/spoolio/lang add to them."""
    out: dict = {}
    for d in (LANG_DIR, DATA_DIR / "lang"):
        for f in sorted(d.glob("*.json")) if d.is_dir() else ():
            try:
                m = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                log.warning("Skipped translation %s: %s", f, exc)
                continue
            if isinstance(m, dict):
                out[f.stem] = {**out.get(f.stem, {}), **{k: v for k, v in m.items() if isinstance(v, str) or k == "_meta"}}
    return out


def orca_lang() -> str:
    try:
        t = (DATA_DIR.parent / "OrcaSlicer.conf").read_text(encoding="utf-8")
        v = json.loads("\n".join(x for x in t.splitlines() if not x.startswith("#")))["app"]["language"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    return v if isinstance(v, str) else ""


def i18n(code: str) -> dict:
    """What the page needs to translate itself and fill the Language card."""
    all_ = langs()
    en = [k for k in all_.get("en", {}) if k != "_meta"]
    o = orca_lang()
    orca = next((c for c in (o, o.split("_")[0]) if c and c in all_ and c != "en"), "en")
    info, maps = [], {}
    for c, m in sorted(all_.items()):
        if c == "en":
            continue
        meta = m.get("_meta") if isinstance(m.get("_meta"), dict) else {}
        keys = [k for k, v in m.items() if k != "_meta" and v]
        done = len(set(keys) & set(en)) if en else len(keys)
        info.append({"code": c, "name": str(meta.get("name") or c), "en": str(meta.get("english") or ""),
                     "by": str(meta.get("by") or ""), "ver": str(meta.get("spoolio") or ""),
                     "done": done, "total": len(en), "pct": round(100 * done / len(en)) if en else 0})
        maps[c] = {k: v for k, v in m.items() if k != "_meta" and v}
    return {"cur": code, "orca": orca, "langs": info, "maps": maps}


def plate_settings() -> tuple[bool, int]:
    settings = cfg()
    return (parse_flag(settings.get("plate_check")),
            parse_margin(settings.get("plate_margin_percent")))


def ui_cfg() -> dict:
    s = cfg()
    return {
        "source": parse_source(s.get("spool_source")),
        "url": s.get("spoolman_url", ""),
        "low_stock": parse_low(s.get("low_stock_grams")),
        "plate_check": parse_flag(s.get("plate_check")),
        "plate_margin": parse_margin(s.get("plate_margin_percent")),
        "weight_display": parse_weights(s.get("weight_display")),
        "show_cart": parse_flag(s.get("show_cart"), default=False),
        "spool_columns": parse_columns(s.get("spool_columns")),
        "progress": parse_progress(s.get("progress")),
        "stats": parse_stats(s.get("stats")),
        "appearance": parse_look(s.get("appearance"), s),
    }


def save_settings(settings: dict) -> bool:
    try:
        _write(SETTINGS_FILE, json.dumps(settings, indent=2))
        return True
    except OSError:
        log.exception("Could not write %s", SETTINGS_FILE)
        return False


def cfg_edit(fn) -> bool:
    with _cfg_lock:
        try:
            s = cfg(True)
        except OSError:
            log.exception("Settings not saved, as they couldn't be read")
            return False
        fn(s)
        return save_settings(s)


def clean_url(url: str | None) -> str:
    return (url or "").strip().rstrip("/")


BAMBU_KEY = "bambu"


def parse_source(value: object) -> str:
    return value if value in ("spoolman", "bambu") else "spoolman"


def source() -> str:
    return parse_source(cfg().get("spool_source"))


def source_name() -> str:
    return "Bambu Cloud" if source() == "bambu" else "Spoolman"


def spool_key() -> str:
    return BAMBU_KEY if source() == "bambu" else cfg().get("spoolman_url", "")


def configured() -> bool:
    return bool(spool_key())


def _hex6(value: object) -> str:
    text = str(value or "").lstrip("#")
    return text[:6].upper() if re.fullmatch(r"[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?", text) else ""


def _int(value: object, default: int = -1) -> int:
    try:
        return int(str(value))
    except ValueError:
        return default


class AuthError(Exception):
    pass


MR_ERRORS = (urllib.error.URLError, OSError, ValueError)


def _try(get, link: dict, path: str) -> dict:
    try:
        return get(link, path)
    except AuthError:
        raise
    except MR_ERRORS:
        return {}


def _num(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


AUDIT_TEXT = ("OrcaSlicer asked whether Spoolio may use this address. Click Allow in its prompt and try again. "
              "If it keeps happening, restart OrcaSlicer, or turn on Full Access under Plugins > Spoolio > Config.")


def err_text(exc: Exception) -> str:
    """The error to show, with OrcaSlicer's permission refusals explained."""
    m = str(exc)
    return AUDIT_TEXT if isinstance(exc, PermissionError) and "audited operation" in m else m


NUM_RX = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")


def _num_or(value: object, default=None):
    if isinstance(value, str) and not NUM_RX.fullmatch(value.strip()):
        return default
    try:
        n = float(value)
    except (TypeError, ValueError):
        return default
    if n != n or abs(n) == float("inf"):
        return default
    return int(n) if n == int(n) else n


def is_newer(latest: str, current: str) -> bool:
    def parts(version):
        return tuple(int(n) for n in re.findall(r"\d+", version)[:3])

    return parts(latest) > parts(current)


def get_release() -> dict:
    """Return ``{"ok": True, "version": ..., "url": ...}`` or ``{"ok": False, "error": ...}``."""
    request = urllib.request.Request(
        RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Spoolio/{PLUGIN_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            error = "No published release found yet"
        else:
            error = f"GitHub returned HTTP {exc.code}"
    except urllib.error.URLError as exc:
        error = f"Could not reach GitHub ({exc.reason})"
    except Exception as exc:
        log.exception("Update check failed")
        return {"ok": False, "error": err_text(exc)}
    else:
        version = str(data.get("tag_name", "")).lstrip("v")
        log.info("Latest release is %s", version)
        return {"ok": True, "version": version, "url": data.get("html_url", "")}
    log.warning("Update check failed: %s", error)
    return {"ok": False, "error": error}


def open_url(url: str) -> bool:
    log.info("Opening %s", url)
    try:
        if webbrowser.open(url):
            return True
        # webbrowser reports "no browser available" (common on Linux) by returning
        # False rather than raising.
        log.warning("No web browser could be launched for %s", url)
        message = f"No web browser could be launched. Open this address yourself:\n{url}"
    except Exception as exc:
        log.exception("Could not open the browser")
        message = f"Could not open the browser: {exc}"
    orca.host.ui.message(message, title=PLUGIN_NAME, icon="error")
    return False


def open_search(query: object) -> None:
    if isinstance(query, str) and query.strip():
        terms = urllib.parse.quote_plus(query.strip()[:MAX_QUERY])
        open_url(SEARCH_URL.format(query=terms))


def split_list(value: object) -> list[str]:
    """Split a slicer list such as ``"a";"b"`` or ``#000;#fff`` into its items."""
    text = "" if value is None else str(value)
    if '"' in text:
        return [quoted or plain.strip() for quoted, plain in re.findall(r'"([^"]*)"|([^;]+)', text)]
    return [item.strip() for item in text.split(";")]


def _fnum(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n == n and abs(n) != float("inf") else None


CAL_RE = re.compile(r"calibration|flow ?rate|pressure advance|\bpa (line|pattern|tower)|temp(erature)? (test|tower)"
                    r"|volumetric speed|retraction (test|tower)|^retraction$|vfa test|input shaping|cornering test", re.I)


def is_cal(name: str) -> bool:
    return bool(CAL_RE.search((name or "").strip()))


def _cells(v: object) -> list[str]:
    return [x.strip() for x in re.split(r"[,;]", str(v if v is not None else "").replace('"', ""))]


def _nsz(name: object) -> str:
    """ "Creality Ender-3 S1 Plus 0.2 nozzle" -> "0.2"."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm\s*)?nozzle", str(name or ""), re.I)
    return f"{float(m.group(1)):g}" if m else ""
