# Spoolio - filament management for OrcaSlicer
# Copyright (c) 2026 Dan J Moore
# Licensed under the PolyForm Shield License 1.0.0, see LICENSE.

import base64
import html
import json
import platform
import re
import time

import orca
import orca.pages

from .core import (
    DATA_DIR,
    DEFAULT_MARGIN,
    DEFAULT_SPOOLMAN_URL,
    FEEDBACK_URL,
    FONT_STACK,
    LOG_FILE,
    LOW_DEFAULT,
    PLUGIN_DIR,
    PLUGIN_NAME,
    PLUGIN_VERSION,
    REFRESH_SECS,
    SETTINGS_FILE,
    THEMES,
    TRANSLATE_URL,
    WFMT,
    _bg,
    cart_on,
    cfg,
    cfg_edit,
    clean_url,
    configured,
    err_text,
    get_release,
    i18n,
    is_newer,
    log,
    open_search,
    open_url,
    parse_columns,
    parse_flag,
    parse_look,
    parse_low,
    parse_margin,
    parse_progress,
    parse_source,
    parse_stats,
    parse_weights,
    source,
    source_name,
    spool_columns,
    ui_cfg,
    weight_mode,
)

WEB = PLUGIN_DIR / "web"


def web(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


LOGO_DATA_URI = "data:image/svg+xml;base64," + base64.b64encode((WEB / "logo.svg").read_bytes()).decode()

LOGO_IMG = f'<img class="logo" src="{LOGO_DATA_URI}" alt="">'

# White line-art tab icon: a gauge arc around a wound spool. get_icon() must return the
# path of an image file; SVG markup or a data: URI shows no icon.
TAB_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
    'fill="none" stroke="#FFFFFF" stroke-width="1.6" stroke-linecap="round">'
    '<path d="M5.636 18.364A9 9 0 1 1 18.364 18.364"/><circle cx="12" cy="12" r="5.5"/>'
    '<circle cx="12" cy="12" r="2"/>'
    '</svg>'
)
TAB_ICON_FILE = DATA_DIR / "spoolio_tab.svg"


def icon_path() -> str:
    try:
        if not TAB_ICON_FILE.exists() or TAB_ICON_FILE.read_text(encoding="utf-8") != TAB_ICON_SVG:
            TAB_ICON_FILE.parent.mkdir(parents=True, exist_ok=True)
            TAB_ICON_FILE.write_text(TAB_ICON_SVG, encoding="utf-8")
    except OSError:
        log.exception("Could not write the tab icon to %s", TAB_ICON_FILE)
        return ""
    return str(TAB_ICON_FILE)


def _fill(template: str, **values: object) -> str:
    """Fills ``__NAME__`` placeholders. Not an f-string, so the CSS and JavaScript keep single braces."""
    return re.sub(r"__([A-Z][A-Z_]*)__", lambda match: str(values[match.group(1)]), template)


# The pages and the tab set overscroll-behavior-x: none so a two-finger trackpad swipe
# can't navigate the embedded browser back or forward, which lands on a blank page.
MAIN_PAGE = web("main.html")

SETTINGS_PAGE = web("settings.html")


def src_where() -> str:
    if source() == "bambu":
        return ""
    return re.sub(r"^https?://", "", cfg().get("spoolman_url", "")).rstrip("/")


def main_html() -> str:
    return _fill(
        MAIN_PAGE,
        LOGO=LOGO_IMG,
        LOGODATA=LOGO_DATA_URI,
        FONT=FONT_STACK,
        PLUGIN_NAME="Spoolio",
        LOW_STOCK_DEFAULT=LOW_DEFAULT,
        REFRESH_MS=REFRESH_SECS * 1000,
    )


def settings_html(c: dict) -> str:
    return _fill(
        SETTINGS_PAGE,
        LOGO=LOGO_IMG,
        LOGODATA=LOGO_DATA_URI,
        FONT=FONT_STACK,
        PLUGIN_NAME="Spoolio",
        VERSION=PLUGIN_VERSION,
        DEFAULT_URL=html.escape(DEFAULT_SPOOLMAN_URL),
        URL=html.escape(c["url"] or DEFAULT_SPOOLMAN_URL),
        LOW_STOCK=c["low_stock"],
        PLATE_CHECKED="checked" if c["plate_check"] else "",
        PLATE_MARGIN=c["plate_margin"],
        WEIGHT_MODE=json.dumps(c["weight_display"]),
        CART_CHECKED="checked" if c["show_cart"] else "",
        COLUMNS=c["spool_columns"],
        PROGRESS=json.dumps(c["progress"]),
        STATS=json.dumps(c["stats"]),
        CUR_CODE=_cur["code"] or "EUR",
        LOG_PATH=html.escape(str(LOG_FILE)),
        STATUS_TEXT="Checking connection...",
        STATUS_CLASS="pending",
        VERIFIED_URL='""',
        SOURCE=json.dumps(c["source"]),
        VERIFIED_BAMBU="false",
        BAMBU_ACCOUNT="",
        BAMBU_STATUS="",
    )


def _split_page(page: str) -> tuple[str, str, str]:
    def between(start: str, end: str, begin: int = 0) -> str:
        a = page.index(start, begin) + len(start)
        return page[a:page.index(end, a)]

    body_start = page.index("<body>")
    return (
        between("<style>", "</style>"),
        between("<body>", "<script>"),
        between("<script>", "</script>", body_start),
    )


# The page templates wrap their sections in <!--name--> ... <!--/name--> markers, so the
# tab can pull them apart and rearrange them.
def _take_header(body: str) -> tuple[str, str]:
    start = body.index("<!--header-->")
    end = body.index("<!--/header-->") + len("<!--/header-->")
    return body[:start] + body[end:], body[start:end]


def _section(body: str, name: str) -> str:
    start = body.index(f"<!--{name}-->") + len(f"<!--{name}-->")
    return body[start:body.index(f"<!--/{name}-->")]


def _hidden(condition: bool) -> str:
    return "view-hidden" if condition else ""


def _button(header: str, button_id: str) -> str:
    return re.search(rf'<button[^>]*id="{button_id}".*?</button>', header, re.S).group(0)


def _scope_css(css: str, root: str) -> str:
    # Both pages style bare elements (body, button, h2...), so each page's rules are
    # prefixed with its view's id to stop them leaking into the other view.
    def scope(selector: str) -> str:
        selector = selector.strip()
        if re.fullmatch(r"from|to|[\d.]+%", selector):
            return selector
        if selector == "*":
            return f"{root}, {root} *"
        if selector in ("html", "body"):
            return root
        for element in ("html ", "body "):
            if selector.startswith(element):
                return f"{root} {selector[len(element):]}"
        return f"{root} {selector}"

    def rule(match: re.Match) -> str:
        selectors = ", ".join(scope(sel) for sel in match.group(2).split(","))
        return f"{match.group(1)}{selectors} {{{match.group(3)}}}"

    return re.sub(r"(\s*)([^{}]+?)\s*\{([^{}]*)\}", rule, css)


# Pinned to the top and outside both views, so the logo and title never move when
# switching. !important stops OrcaSlicer's own button styling repainting the buttons.
TAB_HEADER_CSS = web("header.css")


# Each topic is a card: the settings on the left, beside their preview or guide on the right.
# Narrow windows stack the two halves.
TAB_SETTINGS_CSS = web("settings-tab.css")

TAB_PREVIEW_HTML = """
    <div class="preview" aria-live="polite">
      <div class="preview-count" id="preview-count"></div>
      <ul class="preview-list" id="preview-list"></ul>
      <div class="preview-note" id="preview-note"></div>
    </div>
"""

# Reads the spool list the main view already receives, so the preview needs no requests.
TAB_PREVIEW_JS = web("preview.js")


# Loaded before either view's script. Each view gets its own `orca` object: the
# settings view tags what it sends (both views send "ready"), and a single real
# onMessage handler fans incoming messages out to both views.
TAB_BRIDGE = web("bridge.js")


EDITOR_CSS = web("editor.css")

# The Add Spool / Edit Spool card and the New Spool Detected pop-up.
EDITOR_JS = web("editor.js")


MOVE_CSS = web("move.css")

MOVE_JS = web("move.js")


EMOJI = '"Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji"'
LOOK_FONTS = [
    ("def", "Default", "Spoolio's current font", "Roboto · Segoe UI · San Francisco · Noto Sans", FONT_STACK),
    ("sans", "Classic Sans", "Plain and familiar", "Arial · Helvetica · Liberation Sans",
     f'Arial, Helvetica, "Liberation Sans", "Nimbus Sans", {EMOJI}, sans-serif'),
    ("wide", "Easy Read", "Wider letters, made for screens", "Verdana · DejaVu Sans",
     f'Verdana, "DejaVu Sans", "Bitstream Vera Sans", {EMOJI}, sans-serif'),
    ("serif", "Serif", "Book-style letters", "Georgia · Times New Roman · DejaVu Serif",
     f'Georgia, "Times New Roman", "DejaVu Serif", "Liberation Serif", {EMOJI}, serif'),
    ("mono", "Monospace", "Every letter the same width", "Consolas · Menlo · DejaVu Sans Mono",
     f'Consolas, Menlo, "DejaVu Sans Mono", "Liberation Mono", {EMOJI}, monospace'),
]
LOOK_SIZES = [(90, "Small"), (100, "Default"), (110, "Large"), (120, "Extra Large")]

LOOK_CSS = web("look.css")


def look_html() -> str:
    fo = "".join(
        f'<div class="fo" data-f="{k}"><div class="fo-aa" style=\'font-family:{css} !important\'>Aa</div>'
        f'<div class="fo-t"><div class="fo-n" style=\'font-family:{css} !important\'>{n}</div>'
        f'<div class="fo-s" style=\'font-family:{css} !important\'>{html.escape(s)}</div>'
        f'<div class="fo-w">{w}</div></div><div class="fo-ck"></div></div>'
        for k, n, s, w, css in LOOK_FONTS)
    seg = "".join(f'<label><input type="radio" name="ap-size" value="{v}">{n}</label>' for v, n in LOOK_SIZES)
    row = "".join(f'<span data-z="{v}"><i style="font-size:{round(13 * v / 100)}px">Aa</i>{v}%</span>' for v, _ in LOOK_SIZES)
    return (
        '<div class="srow ap-pane" id="lg-card"><h3><span class="emoji">🗣️</span>Choose a Language</h3><div class="srow-body"><div class="srow-l">'
        '<div class="field-label">Show Spoolio In:</div><div class="lg-dd" id="lg-dd"><button type="button" class="lg-btn" id="lg-btn" aria-haspopup="listbox"></button>'
        '<div class="lg-menu" id="lg-menu" role="listbox" hidden></div></div>'
        '<div class="hint" style="margin-top:10px">Missing words are shown in English. Spool names and other Spoolman data stay as you typed them.</div>'
        '</div><div class="srow-r"><div class="label">Translation</div><div id="lg-info"></div>'
        '<button type="button" class="lg-help" id="lg-help">Help Translate Spoolio ↗</button>'
        '<div class="hint" style="margin-top:8px" id="lg-hint">Spot a mistake? Translations are simple files that anyone can improve on GitHub.</div>'
        '</div></div></div>'
        '<div class="srow ap-pane"><h3><span class="emoji">🔤</span>Configure Font</h3><div class="srow-body"><div class="srow-l">'
        f'<div class="field-label">Choose the Font for the Spoolio Tab:</div><div class="fo-list" id="fo-list">{fo}</div>'
        '<div class="hint">Each option only uses fonts that come with Windows, macOS and Linux, so nothing is downloaded. '
        'If one is missing, the next in its list is used.</div>'
        '</div><div class="srow-r"><div class="label">Preview</div>'
        '<div class="ap-prev"><div class="ap-h">Desk_Organiser_Plate_1</div><div class="ap-bar"><i></i></div>'
        '<div class="ap-nums"><span>Layer 142 / 380 · 2 h 04 min left</span><b>37%</b></div></div>'
        '<div class="ws-card" style="margin-top:10px"><div class="ws-swatch" style="background:#2850a8"></div><div class="ws-main">'
        '<div class="ws-top"><span class="ws-name">PETG HF - Cobalt Blue</span><span>77% · 770 g</span></div>'
        '<div class="ws-bar"><i style="width:77%;background:#2850a8"></i></div><div class="ws-sub">PETG · #2850A8 · 1.75mm</div></div></div>'
        '<div class="ap-prev">The quick brown fox jumps over the lazy dog. 0123456789 g · €24.10</div>'
        '<div class="ap-note"><span>✨</span><span><b>Live preview.</b> The whole tab changes as you pick. '
        'Cancel puts it back, Save &amp; Close keeps it.</span></div>'
        '</div></div></div>'
        '<div class="srow ap-pane"><h3><span class="emoji">🔎</span>Configure Text Size</h3><div class="srow-body"><div class="srow-l">'
        f'<div class="field-label">Show Text and Controls At:</div><div class="seg" id="ap-seg">{seg}</div>'
        '<div class="hint" style="margin-top:14px"><button class="ap-reset" id="ap-reset">Reset Font and Text Size to Default</button></div>'
        f'</div><div class="srow-r"><div class="label">Preview</div><div class="ap-prev"><div class="sz-row" id="sz-row">{row}</div></div>'
        '<div class="hint" style="margin-top:10px">Only the Spoolio tab changes. OrcaSlicer\'s own windows and menus keep their size.</div>'
        '</div></div></div>'
    )


# Font and text size: applied live, put back on Cancel, kept on Save & Close.
LOOK_JS = web("look.js")


PRESET_HTML = """<div class="srow" id="pm-card"><h3><span class="emoji">🧩</span>Configure OrcaSlicer Presets<label class="pm-sw pm-msw"><span>Add Spools as Filament Presets</span><input id="pm-on" type="checkbox"><i></i></label></h3><div class="srow-body"><div class="srow-l">
  <div class="hint warn" id="pm-warn" hidden><strong>!</strong> <span id="pm-wt"></span></div>
  <div class="hint warn" id="pm-skip" hidden><strong>!</strong> <span id="pm-skt"></span></div>
  <div id="pm-opts"><div class="pm-lab">Settings</div><div class="pm-acc">
<div class="pm-sec" data-s="pr"><div class="pm-sh" role="button" tabindex="0" aria-expanded="false"><span class="pm-ic"><svg viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="12" rx="2"/><path d="M8 21h8M12 15v6"/></svg></span><span class="pm-tx"><span class="pm-tt">Presets and Printers</span><span class="pm-sm" id="pm-s-pr"></span></span><span class="pm-chev">&#9656;</span></div><div class="pm-sb"><div class="field-label">Create one preset per:</div><div class="seg"><label><input type="radio" name="pm-per" value="filament">Filament</label><label><input type="radio" name="pm-per" value="spool">Spool</label></div><div class="hint">Spool gives each spool its own preset, with its ID added if the name leaves it out.</div><div class="field-label">Make presets for these printers:</div><div id="pm-prs"></div><div class="hint">A spool loaded in a printer only gets that printer's preset. Use With in Edit Spool changes this.</div><div class="field-label">Name each preset:</div><div class="pm-nm"><input id="pm-name" type="text" maxlength="120" spellcheck="false" autocomplete="off"><button type="button" class="pm-nmr" id="pm-nmr">Reset</button></div><div class="pm-chips" id="pm-chips"><button type="button" data-tok="brand">+ Brand</button><button type="button" data-tok="material">+ Material</button><button type="button" data-tok="name">+ Name</button><button type="button" data-tok="spool">+ Spool ID</button><button type="button" data-tok="printer">+ Printer</button></div><div class="pm-ex" id="pm-ex" hidden>Example: <b></b></div><div class="hint warn" id="pm-nmw" hidden><strong>!</strong> <span></span></div><div class="hint warn" id="pm-nmx" hidden><strong>!</strong> <span></span></div><div class="hint">Click a part to add it, or type your own text between parts. Name is the filament's name in Spoolman. Type any Spoolman extra field in braces to use it too, e.g. {colour}. Leave out Printer if you only make presets for one printer.</div></div></div>
<div class="pm-sec" data-s="base"><div class="pm-sh" role="button" tabindex="0" aria-expanded="false"><span class="pm-ic"><svg viewBox="0 0 24 24"><path d="M12 3 3 8l9 5 9-5-9-5z"/><path d="m3 13 9 5 9-5"/></svg></span><span class="pm-tx"><span class="pm-tt">Base Presets</span><span class="pm-sm" id="pm-s-base"></span></span><span class="pm-chev">&#9656;</span></div><div class="pm-sb"><div class="seg"><label><input type="radio" name="pm-base" value="auto">Printer's Own Preset</label><label><input type="radio" name="pm-base" value="pick">Choose Per Material</label></div><div id="pm-mats"></div><div class="hint">Anything Spoolio doesn't set comes from this preset, or Generic if there is none.</div><label class="check-row pm-tn"><input id="pm-sfx" type="checkbox">Ignore Material Suffixes</label><div class="hint">Match PLA Silk, PLA-CF or PETG HS to PLA or PETG when OrcaSlicer has no preset of that exact type. A + is always ignored, so PLA+ uses PLA.</div></div></div>
<div class="pm-sec" data-s="sm"><div class="pm-sh" role="button" tabindex="0" aria-expanded="false"><span class="pm-ic"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/></svg></span><span class="pm-tx"><span class="pm-tt">Values From Spoolman</span><span class="pm-sm" id="pm-s-sm"></span></span><span class="pm-chev">&#9656;</span></div><div class="pm-sb"><div class="pm-ck"><label class="check-row"><input type="checkbox" data-take="colour">Colour</label><label class="check-row"><input type="checkbox" data-take="temps">Nozzle and Bed Temperatures</label><label class="check-row"><input type="checkbox" data-take="dens">Density and Diameter</label><label class="check-row"><input type="checkbox" data-take="cost">Cost</label></div><label class="check-row pm-tn"><input id="pm-extra" type="checkbox">Match Spoolman Extra Fields</label><div class="hint">Uses any Spoolman extra field named after an OrcaSlicer setting, such as fan_max_speed.</div></div></div>
<div class="pm-sec" data-s="sy"><div class="pm-sh" role="button" tabindex="0" aria-expanded="false"><span class="pm-ic"><svg viewBox="0 0 24 24"><path d="M20 7H8a4 4 0 0 0 0 8h1"/><path d="m17 4 3 3-3 3"/><path d="M4 17h12a4 4 0 0 0 0-8h-1"/><path d="m7 20-3-3 3-3"/></svg></span><span class="pm-tx"><span class="pm-tt">Save OrcaSlicer Settings</span><span class="pm-sm" id="pm-s-sy"></span></span><label class="pm-sw" title="Save OrcaSlicer Settings to Spoolman"><input id="pm-fs" type="checkbox"><i></i></label><span class="pm-chev">&#9656;</span></div><div class="pm-sb"><div id="pm-tm" hidden></div><div class="hint" style="margin-top:10px">Change any filament setting on a Spoolio preset in OrcaSlicer, flow ratio, pressure advance and max volumetric speed included, and Spoolio saves it to Spoolman. Changes made in Spoolman come back to OrcaSlicer too.</div><div class="hint">See or edit them in Edit Spool, OrcaSlicer Settings step.</div><div class="field-label">Save OrcaSlicer changes:</div><div class="seg"><label><input type="radio" name="pm-fsa" value="ask">Ask After Each Slice</label><label><input type="radio" name="pm-fsa" value="auto">Automatically</label></div><div class="field-label">New changes apply to:</div><div class="seg"><label><input type="radio" name="pm-fss" value="printer">This Printer Only</label><label><input type="radio" name="pm-fss" value="all">All Printers</label></div><div class="hint">You can change this for each setting when Spoolio asks.</div><div class="field-label">If a setting changed in both places:</div><div class="seg"><label><input type="radio" name="pm-fsc" value="ask">Ask Me</label><label><input type="radio" name="pm-fsc" value="spoolman">Spoolman Priority</label><label><input type="radio" name="pm-fsc" value="orca">OrcaSlicer Priority</label></div><div class="hint" id="pm-fsn"></div></div></div>
  </div></div>
</div><div class="srow-r" id="pm-prev"></div></div><div class="pm-sync" id="pm-sync"><span class="pm-dot"></span><span id="pm-st"></span><button type="button" class="pm-btn" id="pm-now">Sync Now</button></div></div>"""

PRESET_CSS = web("preset.css")

PRESET_JS = web("preset.js")


# Translates the page in place: every text node, placeholder and tooltip is looked up by its
# English text. Keys with {name} parts match text with anything in those places.
I18N_JS = web("i18n.js")


def tab_html(initial_view: str, c: dict) -> str:
    """The spool list and Settings as two views of one page, under a shared header."""
    main_css, main_body, main_js = _split_page(main_html())
    settings_css, settings_body, settings_js = _split_page(settings_html(c))
    main_body, main_header = _take_header(main_body)
    tabs_at = main_body.index('<div id="tabs"')
    tabs_end = main_body.index("</div>", tabs_at) + len("</div>")
    tabs_bar = main_body[tabs_at:tabs_end]
    main_body = main_body[:tabs_at] + main_body[tabs_end:]
    settings_body, settings_header = _take_header(settings_body)
    on_main = initial_view == "main"
    settings_button = _button(main_header, "settings-btn")
    feedback_button = _button(settings_header, "feedback")
    sec = {name: _section(settings_body, name) for name in (
        "steps", "reorder", "check", "check-hint", "server", "about", "weights", "weights-preview",
        "layout", "layout-preview", "stats", "stats-preview", "printer", "printer-preview", "footer")}
    # The version, update check and log path sit beside the footer buttons.
    footer = sec["footer"]
    version_row = re.search(r'<div class="version-row">.*?</div>', footer, re.S).group(0)
    footer = footer.replace(version_row, f'<div class="foot-diag">{version_row}{sec["about"]}</div>')

    def card(left: str, label: str, right: str) -> str:
        title, rest = re.match(r"\s*(<h3>.*?</h3>)(.*)", left, re.S).groups()
        return (f'<div class="srow">{title}<div class="srow-body"><div class="srow-l">{rest}</div>'
                f'<div class="srow-r"><div class="label">{label}</div>{right}</div></div></div>')

    settings_view = "\n".join([
        card(sec["server"], "How It Works", sec["steps"]),
        card(sec["reorder"], "Preview", TAB_PREVIEW_HTML),
        card(sec["weights"], "Preview", sec["weights-preview"]).replace('class="srow"', 'class="srow moved"', 1),
        card(sec["layout"], "Preview", sec["layout-preview"]).replace('class="srow"', 'class="srow moved"', 1),
        card(sec["check"], "Before You Start", sec["check-hint"]),
        card(sec["printer"], "Preview", sec["printer-preview"]),
        card(sec["stats"], "Preview", sec["stats-preview"]),
        PRESET_HTML,
        look_html(),
        footer,
    ])
    main_scoped = _scope_css(main_css, "#view-main")
    # The card's preview and RFID label reuse the spool list's own card styles.
    pv = "".join(m.group(0).replace("#view-main", "#pc .pv") + "\n"
                 for m in re.finditer(r"#view-main \.spool[^{}]*\{[^}]*\}", main_scoped))
    pv += "".join(m.group(0).replace("#view-main", "#pc .fl") + "\n"
                  for m in re.finditer(r"#view-main \.spool-rfid[^{}]*\{[^}]*\}", main_scoped))
    pv += "#pc .fl .spool-rfid { display: inline-flex; vertical-align: middle; margin: 0; }\n"
    pv += "".join(m.group(0).replace("#view-main", "#pm-real") + "\n"
                  for m in re.finditer(r"#view-main \.spool[^{}]*\{[^}]*\}", main_scoped))
    look = c.get("appearance") or parse_look(None)
    look_js = (LOOK_JS.replace("__FONTS__", json.dumps({k: css for k, _, _, _, css in LOOK_FONTS}))
               .replace("__THEMES__", json.dumps(THEMES))
               .replace("__LOGOSVG__", json.dumps(web("logo.svg")))
               .replace("__LOOK__", json.dumps(look)))
    lang = json.dumps(i18n(look.get("lang", "en")), ensure_ascii=False).replace("</", "<\\/")
    set_tabs = ('<div class="tabs"><button data-st="general" class="on">General</button>'
                '<button data-st="appearance">Appearance</button></div>')
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<link rel="icon" href="{LOGO_DATA_URI}">
<script>window.__spoolioI18n = {lang};{I18N_JS}</script>
<style>
  html, body {{ height: 100%; margin: 0; background: var(--orca-bg); overscroll-behavior-x: none; }}
  body {{ box-sizing: border-box; padding-top: 56px; color: var(--orca-fg); }}
  .view-hidden {{ display: none !important; }}
  #view-settings {{ min-height: 100%; max-width: 1100px; }}
{_fill(TAB_HEADER_CSS, FONT=FONT_STACK)}
{main_scoped}
{_scope_css(settings_css, "#view-settings")}
{TAB_SETTINGS_CSS}
{LOOK_CSS}
{_fill(EDITOR_CSS, FONT=FONT_STACK)}
{_fill(MOVE_CSS, FONT=FONT_STACK)}
{pv}
{_fill(PRESET_CSS, FONT=FONT_STACK)}
</style>
</head>
<body>
<div id="app-header">
  {LOGO_IMG}<h2>Spoolio</h2>
  <span id="tabs-main">{tabs_bar}</span>
  <span id="tabs-set" class="{_hidden(on_main)}">{set_tabs}</span>
  <div class="header-actions">
    <div id="nav-prog" role="status" title="Print Progress" hidden></div>
    <span id="sync-wrap" class="{_hidden(not on_main)}"><button id="sync-btn" title="Get the latest spools, reload your presets and resend failed bookings"><svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/></svg><span>Sync</span></button></span>
    <button id="nav-src" class="icon-b wait" aria-label="Spool source"><svg viewBox="0 0 24 24"><rect x="3.5" y="4" width="17" height="7" rx="1.8"/><rect x="3.5" y="13" width="17" height="7" rx="1.8"/><path d="M7 7.5h.01M7 16.5h.01M11 7.5h5M11 16.5h5"/></svg><i class="sd"></i></button>
    <span id="actions-main" class="{_hidden(not on_main)}">{settings_button}</span>
    <span id="actions-settings" class="{_hidden(on_main)}">{feedback_button}</span>
  </div>
</div>
<div id="nav-card" hidden></div>
<div id="view-main" class="view {_hidden(not on_main)}">{main_body}</div>
<div id="view-settings" class="view {_hidden(on_main)}">{settings_view}</div>
<script>{TAB_BRIDGE}</script>
<script>(function (orca) {{{main_js}}})(window.__spoolio.main);</script>
<script>(function (orca) {{{settings_js}}})(window.__spoolio.settings);</script>
<script>(function (bridge) {{{TAB_PREVIEW_JS}}})(window.__spoolio.settings);</script>
<script>(function (bridge) {{{look_js}}})(window.__spoolio.settings);</script>
<script>(function (orca) {{{EDITOR_JS}}})(window.__spoolio.main);</script>
<script>(function (orca) {{{MOVE_JS}}})(window.__spoolio.main);</script>
<script>(function (orca) {{{PRESET_JS}}})(window.__spoolio.settings);</script>
</body>
</html>
"""


NO_URL = "No Spoolman URL configured yet - click Settings to set one."


class SpoolioPage(orca.pages.PagesPluginCapabilityBase):

    def __init__(self):
        super().__init__()
        self._verified_url = ""
        self._verified_bambu = False
        self._release_url = ""
        self._refreshing = False
        self._testing = False
        self._checking_update = False
        _plate["page"] = self

    def get_name(self):
        return PLUGIN_NAME

    def get_type(self):
        return orca.PluginType.Pages

    def get_icon(self):
        return icon_path()

    def get_ui(self):
        try:
            return tab_html("main" if configured() else "settings", ui_cfg())
        except Exception:
            log.exception("get_ui() raised")
            raise

    def on_message(self, arg0):
        # The base class hints "arg0: str", but a parsed dict arrives; a string is still accepted.
        try:
            data = json.loads(arg0) if isinstance(arg0, str) else arg0
            if not isinstance(data, dict):
                return
            if data.get("type") in ("ready", "refresh", "sync", "save", "presets_info", "presets_sync", "psnap"):
                psnap()
                _snapped.set()
                if data["type"] == "psnap":
                    return
            if data.get("view") == "settings":
                self._on_settings(data)
                return
            msg_type = data.get("type")
            if msg_type in ("ready", "refresh"):
                self._push_data()
                if msg_type == "ready":
                    if _plate["payload"]:
                        send_plate(_plate["payload"])
                    send_heads()
            elif msg_type == "sync":
                self._fs_scan()
                _bg(self._sync)
            elif msg_type == "settings":
                self._open_settings()
            elif msg_type == "open_spoolman":
                url = self._spoolman_url()
                if url:
                    open_url(url)
            elif msg_type == "order":
                open_search(data.get("query"))
            elif msg_type == "printers":
                save_printers(data.get("printers"))
            elif msg_type == "heads_bind" and _sliced["slots"]:
                _bg(run_heads, _sliced["slots"], _sliced["preset"], str(data.get("id") or ""))
            elif msg_type == "live":
                self.post_message({"type": "live", "live": live_poll(), "usage": usage_state(), "new": new_spools(),
                                   "tune": tune_items()})
            elif msg_type == "editor":
                _bg(lambda: self.post_message({"type": "editor", **editor_data()}))
            elif msg_type == "os_base":
                f = data.get("fil") if isinstance(data.get("fil"), dict) else {}
                self.post_message({"type": "os_base", "q": data.get("q"), **set_values(f)})
            elif msg_type == "catalogue":
                _bg(lambda: self.post_message({"type": "catalogue", "q": data.get("q") or "", **catalogue(data.get("q"))}))
            elif msg_type == "spool_save":
                _bg(self._tm_do, "spool_saved", lambda: spool_save(data))
            elif msg_type == "new_skip":
                new_skip(data.get("uid"))
            elif msg_type == "tune_orca":
                self.post_message({"type": "tune_orca", **tune_orca()})
            elif msg_type == "tune_apply":
                _bg(self._tune_apply, data)
            elif msg_type == "fs_scan":
                self._fs_scan(data.get("from") == "slice")
            elif msg_type == "fs_apply":
                _bg(lambda: self.post_message({"type": "fs_done", **fs_apply(data.get("pick"), data.get("never") is True)}))
            elif msg_type == "tm_scan":
                _bg(self._tm_scan, data.get("auto") is True)
            elif msg_type == "tm_later":
                cfg_edit(lambda s: s.update(tm_later=True))
            elif msg_type == "tm_apply":
                _bg(self._tm_do, "tm_moved", tm_apply)
            elif msg_type == "tm_delete":
                _bg(self._tm_do, "tm_deleted", tm_delete)
            elif msg_type == "printer_code":
                save_printer_code(data.get("id"), data.get("code"))
            elif msg_type == "printer_test":
                _bg(lambda: self.post_message(printer_test(data)))
            elif msg_type in ("usage_mode", "usage_book", "usage_undo", "usage_skip", "usage_reopen"):
                _bg(self._usage_do, data)
            elif msg_type == "stats":
                _bg(lambda: self.post_message({"type": "stats", "stats": stats_data(data.get("period"))}))
            elif msg_type == "plate_recheck":
                _bg(recheck)
            elif msg_type == "plate_dismiss":
                _plate.update(payload=None, slots=[])
        except Exception:
            log.exception("on_message() raised (arg0=%r)", arg0)

    def _spoolman_url(self):
        return cfg().get("spoolman_url", "")

    def _usage_do(self, data):
        try:
            state = usage_action(data)
        except Exception:
            # The page waits for a reply before its buttons work again.
            log.exception("A booking action failed")
            state = usage_state()
        self.post_message({"type": "usage", "usage": state})

    def _tm_scan(self, auto):
        r = tm_state(auto)
        if r is not None:
            self.post_message({"type": "tm", "auto": auto, **r})

    def _tm_do(self, kind, fn):
        r = fn()
        self.post_message({"type": kind, **r})
        if r["ok"]:
            self._push_data()

    def _fs_scan(self, slice_: bool = False):
        items = fs_scan()
        if not items:
            return
        # Base values for these settings, read here on OrcaSlicer's thread for the next sync.
        _snap["want"].update(x["k"] for x in items)
        psnap()

        def worker():
            try:
                r = fs_check(items)
            except Exception as exc:
                log.warning("Couldn't compare OrcaSlicer edits with Spoolman: %s", exc)
                return
            if not r["items"]:
                return
            if r["auto"] and not any(x["clash"] for x in r["items"]):
                pick = {x["id"]: "all" if r["scope"] == "all" else "printer" for x in r["items"]}
                self.post_message({"type": "fs_done", "auto": True, **fs_apply(pick)})
                return
            self.post_message({"type": "fs", **r})
            if slice_:
                n = len(r["items"])
                txt = (f"Spoolio: you changed {n} setting{'s' if n != 1 else ''} on {r['items'][0]['preset']}. "
                       f"Open the Spoolio tab to save {'them' if n != 1 else 'it'} to Spoolman.")
                if not is_repeat(txt):
                    push_notice("info", txt)

        _bg(worker)

    def _tune_apply(self, data):
        save = data.get("save") is True
        result = tune_apply(data.get("ids"), save)
        self.post_message({"type": "tune_done", "save": save, **result})
        if save and result["ok"]:
            self._push_data()

    def _push_data(self):
        url = self._spoolman_url()
        if source() == "spoolman" and not url:
            self.post_message({
                "type": "spools",
                "ok": False,
                "error": NO_URL,
                "src_name": source_name(),
            })
            return
        if self._refreshing:
            return
        self._refreshing = True
        _local_sync()

        def worker():
            try:
                result = self._spools_post()
            finally:
                self._refreshing = False
            if result.get("ok"):
                presets_sync(result["spools"] if source() == "spoolman" else None)

        _bg(worker)

    def _spools_post(self) -> dict:
        try:
            result = load_spools()
        except Exception as exc:
            log.exception("Spool refresh failed")
            result = {"ok": False, "error": err_text(exc)}
        self.post_message({"type": "spools", "low_stock_grams": parse_low(cfg().get("low_stock_grams")),
                           "weight_display": weight_mode(), "show_cart": cart_on(),
                           "spool_columns": spool_columns(), "can_edit": source() == "spoolman",
                           "src_name": source_name(), "src_where": src_where(),
                           "src_ver": sm_version() if source() == "spoolman" and result.get("ok") else "",
                           **self._sst(result), **printer_state(), **result})
        return result

    def _sst(self, result: dict) -> dict:
        if not result.get("ok") or not ui_cfg()["appearance"]["show"].get("hover"):
            return {}
        try:
            return {"sst": spool_stats(), "sign": cur_sign() if source() == "spoolman" else ""}
        except Exception:
            log.exception("Spool stats failed")
            return {}

    def _sync(self):
        """The Sync button: pull spools, resend failed bookings, then rewrite and reload the presets."""
        sm = source() == "spoolman"
        out = {"type": "sync_done", "src": source_name(), "time": time.strftime("%H:%M")}
        if sm and not self._spoolman_url():
            self.post_message({**out, "ok": False, "err": NO_URL})
            return
        _local_sync()
        res = self._spools_post()
        out.update(ok=bool(res.get("ok")), err=res.get("error") or "", n=len(res.get("spools") or []))
        if out["ok"]:
            if sm:
                out.update(usage_retry(), usage=usage_state())
            if parse_presets(cfg().get("presets"))["on"]:
                st = presets_sync(res["spools"] if sm else None, force=True)
                out.update(pn=st.get("n") or 0, perr=st.get("err") or "")
        log.info("Sync: %s", {k: v for k, v in out.items() if k != "usage"})
        self.post_message(out)

    def _save_settings(self, url, low_stock, plate_check=True,
                       plate_margin=DEFAULT_MARGIN, weight="both", cart=False, src="spoolman",
                       progress=None, columns=None, stats=None, look=None, presets=None):
        settings = {}

        switched = parse_source(src) != source()

        def put(s):
            s["spool_source"] = parse_source(src)
            if s["spool_source"] == "spoolman":
                s["spoolman_url"] = clean_url(url)
            s["low_stock_grams"] = parse_low(low_stock)
            s["plate_check"] = parse_flag(plate_check)
            s["plate_margin_percent"] = parse_margin(plate_margin)
            s["weight_display"] = parse_weights(weight)
            s["show_cart"] = parse_flag(cart, default=False)
            if columns is not None:
                s["spool_columns"] = parse_columns(columns)
            if progress is not None:
                s["progress"] = parse_progress(progress)
            if stats is not None:
                s["stats"] = parse_stats(stats)
            if presets is not None:
                old = parse_presets(s.get("presets"))
                s["presets"] = (parse_presets({**presets, "use": old["use"], "tune": old["tune"]})
                                    if isinstance(presets, dict) else old)
            if look is not None:
                ap = s["appearance"] = parse_look(look, s)
                s["weight_display"] = {v: k for k, v in WFMT.items()}[ap["wfmt"]]
                if ap["cols"] != "auto":
                    s["spool_columns"] = int(ap["cols"])
            settings.update(s)

        if cfg_edit(put):
            if switched:
                usage_forget()
            log.info("Settings saved (url=%s, low stock=%s g, filament check=%s, margin=%s%%)",
                     url, settings["low_stock_grams"], settings["plate_check"],
                     settings["plate_margin_percent"])
            return True
        orca.host.ui.message(
            f"Could not write settings to {SETTINGS_FILE}. Check that this folder is writable.",
            title=PLUGIN_NAME,
            icon="error",
        )
        return False

    def _after_save(self):
        self._push_data()

    def _open_settings(self):
        c = ui_cfg()
        self.post_message({"type": "show_view", "view": "settings", **c,
                           "cur_code": _cur["code"] or "EUR"})
        self._check_connection(c["url"])

    def _settings_post(self, data):
        self.post_message({**data, "view": "settings"})

    def _settings_close(self):
        self.post_message({"type": "show_view", "view": "main", "appearance": ui_cfg()["appearance"]})

    def _check_connection(self, url, src=None):
        if self._testing:
            return
        self._testing = True
        src = parse_source(src or source())

        def worker():
            try:
                info = bambu_ping() if src == "bambu" else ping(url)
            except Exception as exc:
                log.exception("Connection test failed")
                info = {"ok": False, "error": err_text(exc)}
            finally:
                self._testing = False
            if src == "bambu":
                self._verified_bambu = bool(info.get("ok"))
            elif info.get("ok"):
                self._verified_url = clean_url(url)
            self._settings_post({"type": "test_result", "source": src, "url": url, **info})

        _bg(worker)

    def _bambu_sign_in(self, data):
        if data.get("action") == "sign_out":
            self._verified_bambu = False

        def worker():
            result = bambu_sign_in(data)
            self._settings_post({"type": "bambu_auth_result", **result})

        _bg(worker)

    def _on_settings(self, data):
        msg_type = data.get("type")
        if msg_type == "ready":
            self._check_connection(self._spoolman_url())
        elif msg_type == "test":
            url = (data.get("url") or "").strip()
            self._check_connection(url, data.get("source"))
        elif msg_type == "save":
            url = (data.get("url") or "").strip()
            src = parse_source(data.get("source"))
            verified = (self._verified_bambu if src == "bambu"
                        else clean_url(url) == self._verified_url)
            if not verified:
                self._settings_post({
                    "type": "test_result",
                    "source": src,
                    "ok": False,
                    "url": url,
                    "error": "Test the connection successfully before saving.",
                })
                return
            saved = self._save_settings(url, data.get("low_stock"), data.get("plate_check"),
                                        data.get("plate_margin"), data.get("weight_display"),
                                        data.get("show_cart"), src, data.get("progress"),
                                        data.get("spool_columns"), data.get("stats"), data.get("appearance"),
                                        data.get("presets"))
            if saved:
                self._after_save()
                self._settings_close()
        elif msg_type == "bambu_auth":
            self._bambu_sign_in(data)
        elif msg_type == "presets_info":
            _bg(lambda: self._settings_post(presets_info(data.get("cfg"))))
        elif msg_type == "presets_sync":
            self._fs_scan()
            _bg(lambda: (presets_sync(force=True), self._settings_post(presets_info(data.get("cfg")))))
        elif msg_type == "fs_remove":
            _bg(lambda: (fs_remove(data.get("ent"), data.get("id"), data.get("sc"), data.get("k")),
                         self._settings_post(presets_info(data.get("cfg")))))
        elif msg_type == "feedback":
            open_url(FEEDBACK_URL)
        elif msg_type == "translate":
            open_url(TRANSLATE_URL)
        elif msg_type == "check_update":
            if self._checking_update:
                return
            self._checking_update = True

            def worker():
                try:
                    result = get_release()
                    if result["ok"]:
                        self._release_url = result["url"]
                        result["newer"] = is_newer(result["version"], PLUGIN_VERSION)
                except Exception as exc:
                    log.exception("Update check failed")
                    result = {"ok": False, "error": err_text(exc)}
                finally:
                    self._checking_update = False
                self._settings_post({"type": "update_result", **result})

            _bg(worker)
        elif msg_type == "release" and self._release_url.startswith("https://"):
            open_url(self._release_url)
        elif msg_type == "cancel":
            self._settings_close()

    def on_load(self):
        log.info(
            "%s %s loaded as a native tab (Python %s, %s)",
            PLUGIN_NAME,
            PLUGIN_VERSION,
            platform.python_version(),
            platform.platform(),
        )

    def on_unload(self):
        log.info("Unloading")


from .bambu_cloud import bambu_ping, bambu_sign_in
from .live.bambu import save_printer_code
from .live.links import _local_sync, live_poll, printer_test
from .plate import (
    _plate,
    _sliced,
    is_repeat,
    push_notice,
    recheck,
    run_heads,
    send_heads,
    send_plate,
)
from .presets import _snap, _snapped, parse_presets, presets_info, presets_sync, psnap, set_values
from .printers import printer_state, save_printers
from .spoolman import (
    _cur,
    catalogue,
    editor_data,
    load_spools,
    new_skip,
    ping,
    sm_version,
    spool_save,
)
from .stats import cur_sign, spool_stats, stats_data
from .sync_all import fs_apply, fs_check, fs_remove, fs_scan
from .tuning import tm_apply, tm_delete, tm_state, tune_apply, tune_items, tune_orca
from .usage import new_spools, usage_action, usage_forget, usage_retry, usage_state
