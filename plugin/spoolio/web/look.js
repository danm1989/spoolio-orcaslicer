
  var F = __FONTS__, P = __THEMES__, saved = __LOOK__, KEYS = ["accent", "accentFg", "bg", "card", "border", "fg", "muted"];
  var C = [["accent", "Accent", "Buttons and tabs"], ["accentFg", "Text on Accent", "On accent buttons"], ["bg", "Background", "Behind everything"],
    ["card", "Cards", "Spools and panels"], ["border", "Borders", "Edges and lines"], ["fg", "Text", "Main text"], ["muted", "Muted Text", "Helper text"]];
  var cp = function (o) { return JSON.parse(JSON.stringify(o)); }, cur = cp(saved);
  var DEF = { font: "def", size: 100, theme: "dark", custom: cp(P.dark), density: "comfy", cols: saved.cols, swatch: "circle",
    show: { tag: true, mat: true, hex: true, dia: true, loc: false, rfid: true, cart: true }, units: "g", wfmt: "both", motion: false, cb: false, lang: "en", logo: "theme" };
  var $ = function (s) { return document.querySelector(s); }, $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  function hx(h) { h = h.replace("#", ""); return [0, 2, 4].map(function (i) { return parseInt(h.substr(i, 2), 16); }); }
  function lum(h) { var c = hx(h).map(function (v) { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; }
  function ratio(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); }
  var pal = function (a) { return a.theme === "custom" ? a.custom : P[a.theme]; };
  window.__spoolioAp = function () { return cur; };

  // The logo is logo.svg with its colours swapped: filament, gauge, flange and hub, two stops each.
  var LG = __LOGOSVG__, LGOLD = ["#4BE3BC", "#17A98A", "#5EEAB4", "#10B981", "#EEF0F4", "#8F99A8", "#454E5D", "#1E232B", "#8E98A8"];
  var LOGOS = [["theme", "Match Theme"], ["original", "Original"], ["coral", "Coral"], ["gold", "Gold"], ["ocean", "Ocean"],
    ["violet", "Violet"], ["rose", "Rose"], ["graphite", "Graphite"], ["rainbow", "Rainbow"]];
  var SP = " #eef0f4 #8f99a8 #454e5d #1e232b", LGC = {
    original: "#4be3bc #17a98a #5eeab4 #10b981" + SP, coral: "#ff8a6b #e8502f #ffb199 #ff6b47" + SP,
    gold: "#ffd970 #e8a91e #ffe59a #f2b72c" + SP, ocean: "#6dbbff #2d86e0 #9bd1ff #3b97ee" + SP,
    violet: "#b49bff #7c55e6 #cdbbff #8f6cf0" + SP, rose: "#ff8fc0 #e0457f #ffb3d4 #ee5a92" + SP,
    graphite: "#b9c0cb #646d7b #e2e6ec #9aa3b1 #8b94a1 #444b57 #333943 #12151a", rainbow: "#ef4444 #8b5cf6 #f97316 #8b5cf6" + SP };
  var RB = ["#ef4444", "#f97316", "#facc15", "#22c55e", "#3b82f6", "#8b5cf6"];
  function mix(a, b, t) {
    var y = hx(b);
    return "#" + hx(a).map(function (v, i) { return ("0" + Math.round(v + (y[i] - v) * t).toString(16)).slice(-2); }).join("");
  }
  function matched(p) {
    var a = p.accent, W = "#ffffff", K = "#000000", i = 0;
    while (ratio(a, p.bg) < 2 && i++ < 10) a = mix(a, p.fg, .12);  // an accent close to the background would vanish
    var base = lum(p.card) < lum(p.fg) ? p.card : p.fg;
    return [mix(a, W, .28), mix(a, K, .08), mix(a, W, .45), mix(a, W, .08),
      lum(p.bg) < .4 ? mix(mix(p.fg, W, .4), a, .06) : mix(mix(p.muted, W, .72), a, .06), mix(p.muted, a, .12),
      mix(base, W, .14), mix(base, K, .3)];
  }
  function logo(k, p) {
    var c = k === "theme" ? matched(p) : LGC[k].split(" ");
    var s = LG.replace(/#[0-9A-F]{6}/g, function (h) { var i = LGOLD.indexOf(h); return i < 0 ? h : i < 8 ? c[i] : p.muted; });
    if (k === "rainbow") s = s.replace(/<circle [^>]*url\(#b-te\)[^>]*>/, '<g transform="rotate(-90 128 128)">' + RB.map(function (col, i) {
      return '<circle cx="128" cy="128" r="54" fill="none" stroke="' + col + '" stroke-width="40" stroke-dasharray="' + (i < 5 ? 57.2 : 56.55) +
        ' 339.3" stroke-dashoffset="' + (-56.549 * i).toFixed(2) + '"/>';
    }).join("") + "</g>");
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(s);
  }
  function logos() {
    var p = pal(cur), src = logo(cur.logo, p);
    $$(".lo").forEach(function (b) {
      var on = b.dataset.lo === cur.logo;
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on);
      b.firstChild.src = logo(b.dataset.lo, p);
    });
    $$(".lo-pv img").forEach(function (i) { i.src = src; });
    var key = function (t, col) { return '<div><i style="background:' + col + '"></i>' + t + "</div>"; };
    $("#lo-key").innerHTML = cur.logo !== "theme" ? "" : "<span>Taken from your theme:</span>" +
      key("Accent: filament and gauge", p.accent) + key("Text and Muted Text: spool flange", p.muted) + key("Cards: spool hub", p.card);
  }

  function apply(a) {
    var r = document.documentElement, p = pal(a), map = { accent: "accent", accentFg: "accent-fg", bg: "bg", border: "border", fg: "fg", muted: "muted" };
    Object.keys(map).forEach(function (k) { r.style.setProperty("--orca-" + map[k], p[k]); });
    r.style.setProperty("--sp-card", p.card);
    r.style.setProperty("--sp-rad", p.radius + "px");
    r.style.background = p.bg; r.style.color = p.fg;
    r.classList.add("th");
    r.classList.toggle("lt", lum(p.bg) > .4);
    r.classList.toggle("dn-c", a.density === "compact"); r.classList.toggle("dn-s", a.density === "spacious");
    r.style.setProperty("--sp-sw", { compact: "32px", comfy: "42px", spacious: "52px" }[a.density]);
    ["circle", "spool", "square", "pill"].forEach(function (s) { r.classList.toggle("sw-" + s, a.swatch === s); });
    r.classList.toggle("hd-tag", !a.show.tag); r.classList.toggle("hd-rfid", !a.show.rfid); r.classList.toggle("hd-cart", !a.show.cart);
    r.classList.toggle("rm", a.motion); r.classList.toggle("cb", a.cb);
    var css = F[a.font] || "";
    r.style.setProperty("--apf", css);
    r.classList.toggle("apf", !!css && a.font !== "def");
    r.style.zoom = a.size === 100 ? "" : a.size / 100;
    var lg = $("#app-header img.logo");
    if (lg) lg.src = logo(a.logo, p);
    window.__spoolioRelook(a);
    if (window.__spoolioLang) window.__spoolioLang(a.lang);
  }

  function wt(g) {
    if (cur.units === "kg") return (g / 1000).toFixed(g < 100 ? 3 : 2) + " kg";
    return Math.round(g).toLocaleString("en-GB") + " g";
  }
  var sw = function (cls, c) { return '<div class="tp-sw ' + cls + '" style="background-color:' + c + '"></div>'; };
  function card(nm, br, col, g, pc, sub, low) {
    var a = cur, ws = a.wfmt === "pct" ? pc + "%" : (a.wfmt === "both" ? '<span style="color:var(--orca-muted);font-size:12px">' + pc + '% · </span>' : "") + wt(g);
    return '<div class="tp-card">' + (a.show.tag ? '<span class="tp-tag">' + br + '</span>' : "") + '<div class="tp-sc">' + sw(a.swatch, col) + (a.show.rfid ? '<span class="tp-rf">RFID</span>' : "") + '</div>' +
      '<div class="tp-mn"><div class="tp-tp"><b>' + nm + '</b><span' + (low ? ' style="color:' + (a.cb ? "#e69f00" : "#da5f4a") + '"' : "") + '>' + (low && a.cb ? "▼ " : "") + ws +
      (low && a.show.cart ? ' <i class="tp-cart">🛒</i>' : "") + '</span></div>' +
      '<div class="tp-tr"><i style="width:' + pc + '%;background:' + col + '"></i></div><div class="tp-sb">' + sub + '</div></div></div>';
  }
  function sub(m, h, d, l) { var a = cur.show; return [a.mat && m, a.hex && h, a.dia && d, a.loc && "📍 " + l].filter(Boolean).join(" · "); }
  function thumb(q) {
    return '<div class="th-m"><div style="background:' + q.bg + ';position:absolute;inset:0"><div class="bar" style="background:' + q.card + ';border-bottom:1px solid ' + q.border + '"><i style="background:' + q.accent + '"></i><i style="background:' + q.border + '"></i></div>' +
      ["#c12e1f", "#2850a8"].map(function (c, i) {
        return '<div class="cd" style="background:' + q.card + ';border-color:' + q.border + '"><b style="background:' + c + '"></b><s style="background:' + q.fg + ';opacity:.7;max-width:' + (i ? 50 : 70) + '%"></s><s style="background:' + q.accent + ';max-width:18%"></s></div>';
      }).join("") + '</div></div>';
  }
  function themes() {
    $("#th-grid").innerHTML = [["light", "Light", "Bright and clean"], ["dark", "Dark", "Easy on the eyes"], ["custom", "Custom", "Your own colours"]].map(function (t) {
      return '<div class="th" data-th="' + t[0] + '">' + thumb(t[0] === "custom" ? cur.custom : P[t[0]]) + '<div class="th-f"><span class="th-n">' + t[1] + '</span><span class="fo-ck"></span></div><div class="th-s">' + t[2] + '</div></div>';
    }).join("");
  }
  function pane() {
    var from = ["light", "dark"].map(function (k) {
      return '<button data-from="' + k + '"><i style="background:' + P[k].bg + ';border-color:' + P[k].accent + '"></i>' + (k === "light" ? "Light" : "Dark") + '</button>';
    }).join("");
    var cc = C.map(function (c) {
      return '<label class="tb-c"><input type="color" data-c="' + c[0] + '"><div><b>' + c[1] + '</b><span>' + c[2] + '</span></div><input type="text" maxlength="7" spellcheck="false" data-hx="' + c[0] + '"></label>';
    }).join("");
    var seg = function (n, o) { return '<div class="seg" data-seg="' + n + '">' + o.map(function (x) { return '<label><input type="radio" name="th-' + n + '" value="' + x[0] + '">' + x[1] + '</label>'; }).join("") + '</div>'; };
    var ck = function (k, t) { return '<label class="check-row"><input type="checkbox" data-show="' + k + '">' + t + '</label>'; };
    var h =
      '<div class="srow ap-pane th-pane"><h3><span class="emoji">🎨</span>Choose a Theme</h3><div class="th-grid" id="th-grid"></div>' +
        '</div>' +
      '<div class="srow ap-pane" id="tb"><h3><span class="emoji">🖌️</span>Build Your Theme</h3><div class="srow-body"><div class="srow-l">' +
        '<div class="field-label">Start From:</div><div class="tb-from">' + from + '</div>' +
        '<div class="tb-cols">' + cc + '</div>' +
        '<div class="tb-row"><span class="field-label" style="margin:0">Card Corners:</span>' + seg("rad", [[4, "Sharp"], [10, "Soft"], [14, "Rounded"], [20, "Round"]]) + '</div>' +
        '<div class="tb-acts"><button class="rs" id="tb-reset">↺ Reset Custom Theme</button><button id="tb-copy">Copy Theme Code</button><button id="tb-paste">Paste Theme Code</button></div>' +
        '<div class="tb-paste" id="tb-pbox" hidden><input type="text" id="tb-code" spellcheck="false" placeholder="Paste a Theme Code"><button id="tb-apply">Apply</button></div>' +
        '<div class="hint">Theme codes let you share a theme with other Spoolio users.</div>' +
      '</div><div class="srow-r"><div class="label">Preview</div><div class="tp" id="tp"></div>' +
        '<div class="label" style="margin-top:14px">Readability</div><div class="tp-ck" id="tp-ck"></div></div></div></div>' +
      '<div class="srow ap-pane"><h3><span class="emoji">✨</span>Spoolio Logo</h3><div class="srow-body"><div class="srow-l">' +
        '<div class="field-label">Logo Colours:</div><div class="lo-grid">' + LOGOS.map(function (l) {
          return '<button type="button" class="lo" data-lo="' + l[0] + '"><img alt=""><span>' + l[1] + '</span></button>';
        }).join("") + '</div>' +
        '<div class="hint">Match Theme follows your theme. The others stay the same in every theme.</div>' +
      '</div><div class="srow-r"><div class="label">Preview</div><div class="lo-pv"><div class="lo-bar"><img alt=""><b translate="no">Spoolio</b></div>' +
        '<img class="lo-big" alt=""></div><div id="lo-key"></div></div></div></div>';
    var h2 =
      '<div class="srow ap-pane"><h3><span class="emoji">📐</span>Configure Layout</h3><div class="srow-body"><div class="srow-l">' +
        '<div class="field-label">Spacing:</div>' + seg("density", [["compact", "Compact"], ["comfy", "Comfortable"], ["spacious", "Spacious"]]) +
        '<div class="hint" style="margin:-6px 0 14px">Compact fits more spools on screen.</div>' +
        '<div class="field-label">Spool List Columns:</div>' + seg("cols", [["1", "One"], ["2", "Two"], ["auto", "Auto"]]) +
        '<div class="hint">Auto uses two columns when the window is wide enough.</div>' +
      '</div><div class="srow-r"><div class="label">Preview</div><div id="dn-prev"></div></div></div></div>' +
      '<div class="srow ap-pane"><h3><span class="emoji">🧵</span>Configure Spool Cards</h3><div class="srow-body"><div class="srow-l">' +
        '<div class="field-label">Colour Swatch:</div><div class="sw-opts">' +
          [["circle", "Circle"], ["spool", "Spool"], ["square", "Square"], ["pill", "Pill"]].map(function (s) { return '<div class="sw-o" data-sw="' + s[0] + '">' + sw(s[0], "#2850a8") + s[1] + '</div>'; }).join("") + '</div>' +
        '<div class="field-label">Show on Each Card:</div><div class="ck-grid">' +
          ck("tag", "Manufacturer Tag") + ck("mat", "Material") + ck("hex", "Colour Code") + ck("dia", "Diameter") + ck("loc", "Location") + ck("rfid", "RFID Chip") + ck("cart", "Cart Button") + '</div>' +
        '<div class="hint" style="margin-top:4px">The cart button only shows on low spools.</div>' +
        '<div class="field-label" style="margin-top:14px">Spool Stats:</div>' + ck("hover", "Show Stats Tooltip") +
        '<div class="hint" style="margin-top:4px">Shows usage trends, drying and recent prints when you rest the pointer on a spool. Turn it off to keep the plain tooltip.</div>' +
      '</div><div class="srow-r"><div class="label">Preview</div><div id="cd-prev"></div></div></div></div>' +
      '<div class="srow ap-pane"><h3><span class="emoji">⚖️</span>Configure Weights</h3><div class="srow-body"><div class="srow-l">' +
        '<div class="field-label">Units:</div>' + seg("units", [["g", "Grams"], ["kg", "Kilograms"]]) +
        '<div class="field-label">Show Remaining As:</div>' + seg("wfmt", [["w", "Weight"], ["pct", "Percent"], ["both", "Both"]]) +
        '<div class="hint">Spoolman still stores grams. Only the display changes.</div>' +
      '</div><div class="srow-r"><div class="label">Preview</div><div class="tp" id="wt-prev"></div></div></div></div>' +
      '<div class="srow ap-pane"><h3><span class="emoji">♿</span>Configure Accessibility</h3><div class="srow-body"><div class="srow-l">' +
        '<label class="check-row"><input type="checkbox" id="ac-motion">Reduce Motion</label><div class="hint" style="margin:-6px 0 14px 24px">Stops moving bars, fades and slides.</div>' +
        '<label class="check-row"><input type="checkbox" id="ac-cb">Colour-Blind Friendly Status Colours</label><div class="hint" style="margin:-6px 0 14px 24px">Uses blue and orange, plus a shape on each status.</div>' +
        '<div class="hint ap-all"><button class="ap-reset" id="ap-all">Reset All Appearance Settings</button></div>' +
      '</div><div class="srow-r"><div class="label">Preview</div><div class="tp"><div class="tp-chips"><span class="tp-chip ok">Enough Filament</span><span class="tp-chip warn">Running Short</span><span class="tp-chip bad">Low Stock</span></div>' +
        '<div class="tp-ok"><i></i>Live Link Connected</div><div class="tp-anim"></div></div></div></div></div>';
    var vs = $("#view-settings"), fp = $$("#view-settings > .ap-pane:not(#lg-card)")[0], ft = $("#view-settings > .footer");
    var d = document.createElement("div");
    d.innerHTML = h; while (d.firstChild) vs.insertBefore(d.firstChild, fp);
    d.innerHTML = h2; while (d.firstChild) vs.insertBefore(d.firstChild, ft);
    document.body.insertAdjacentHTML("beforeend", '<div id="th-toast"></div>');
  }
  function toast(s) { var t = $("#th-toast"); t.textContent = s; t.classList.add("on"); clearTimeout(t._t); t._t = setTimeout(function () { t.classList.remove("on"); }, 2600); }
  function code() { return "SPOOLIO-THEME:" + btoa(JSON.stringify(cur.custom)); }
  function copy() {
    var c = code(), done = function () { toast("✓ Theme Code Copied"); };
    var old = function () {
      var t = document.createElement("textarea"); t.value = c; document.body.appendChild(t); t.select();
      try { document.execCommand("copy"); done(); } catch (e) { toast("Couldn't copy. Select the code in the box instead."); }
      t.remove();
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(c).then(done, old); else old();
  }
  function paste(t) {
    try {
      var o = JSON.parse(atob(String(t).trim().replace(/^SPOOLIO-THEME:/i, "")));
      KEYS.forEach(function (k) { if (!/^#[0-9a-f]{6}$/i.test(o[k])) throw 0; });
      cur.custom = { radius: [4, 10, 14, 20].indexOf(o.radius) >= 0 ? o.radius : 14 };
      KEYS.forEach(function (k) { cur.custom[k] = o[k].toLowerCase(); });
      cur.theme = "custom"; $("#tb-pbox").hidden = true; sync(); toast("✓ Theme Applied");
    } catch (e) { toast("That isn't a Spoolio theme code."); }
  }
  function prev() {
    var p = pal(cur);
    $("#tp").innerHTML = '<div class="tp-bar"><b>Spools</b><em>Sort &amp; Filter ▾</em><span>+ Add Spool</span></div>' +
      card("PETG HF - Cobalt Blue", "Bambu Lab", "#2850a8", 770, 77, sub("PETG", "#2850A8", "1.75mm", "AMS 1")) +
      card("PLA Basic - Jade White", "Bambu Lab", "#f2f2ec", 32, 3, sub("PLA", "#F2F2EC", "1.75mm", "Shelf"), 1);
    var r = function (n, a, b) { var v = ratio(a, b); return '<div><span>' + n + '</span><b class="' + (v >= 4.5 ? "ok" : v >= 3 ? "mid" : "no") + '">' + v.toFixed(1) + ' : 1 · ' + (v >= 4.5 ? "Easy to Read" : v >= 3 ? "Hard to Read" : "Too Faint") + '</b></div>'; };
    $("#tp-ck").innerHTML = r("Text on Cards", p.fg, p.card) + r("Helper Text", p.muted, p.card) + r("Accent Buttons", p.accentFg, p.accent);
    var pad = { compact: "7px 10px 5px", comfy: "12px 13px 9px", spacious: "17px 16px 14px" }[cur.density];
    $("#dn-prev").innerHTML = '<div class="tp" style="padding:4px 12px 10px">' + [["PLA Matte - Black", "#111111", 640, 64], ["PLA Basic - Red", "#c12e1f", 530, 53], ["PETG HF - Cobalt Blue", "#2850a8", 770, 77]].map(function (s) {
      return card(s[0], "Bambu Lab", s[1], s[2], s[3], sub("PLA", s[1].toUpperCase(), "1.75mm", "AMS 1")).replace('class="tp-card"', 'class="tp-card" style="padding:' + pad + '"');
    }).join("") + '</div>';
    $("#cd-prev").innerHTML = '<div class="tp" style="padding-top:4px">' + card("PLA Basic - Jade White", "Bambu Lab", "#f2f2ec", 32, 3, sub("PLA", "#F2F2EC", "1.75mm", "Shelf"), 1) + '</div>';
    logos();
    $("#wt-prev").innerHTML = [["PLA Matte - Black", "#111111", 640, 64], ["PLA Basic - Jade White", "#f2f2ec", 32, 3]].map(function (s, i) {
      return card(s[0], "Bambu Lab", s[1], s[2], s[3], sub("PLA", s[1].toUpperCase(), "1.75mm", "AMS 1"), i);
    }).join("");
  }
  var I = window.__spoolioI18n || { langs: [], orca: "en" };
  function lgFind(c) { return I.langs.filter(function (l) { return l.code === c; })[0]; }
  function lgRow(c) {
    if (c === "orca") { var o = lgFind(I.orca); return { code: c, name: "Match OrcaSlicer", sub: "OrcaSlicer is set to " + (o ? o.name : "English"), badge: "◐" }; }
    if (c === "en") return { code: c, name: "English", sub: "", badge: "EN" };
    var l = lgFind(c); return l ? { code: c, name: l.name, sub: l.en, badge: c.split("_")[0].toUpperCase(), pct: l.pct } : null;
  }
  function lang() {
    var r = lgRow(cur.lang) || lgRow("en"), no = function (c) { return c === "orca" ? "" : ' translate="no"'; };
    $("#lg-btn").innerHTML = '<span class="lg-c">' + esc(r.badge) + '</span><b' + no(r.code) + '>' + esc(r.name) + '</b>' +
      (r.sub && r.code !== "orca" ? '<span class="lg-s" translate="no">' + esc(r.sub) + '</span>' : "") + '<span class="lg-ch">▾</span>';
    $("#lg-menu").innerHTML = ["orca", "en"].concat(I.langs.map(function (l) { return l.code; })).map(function (c, i) {
      var x = lgRow(c);
      return (i === 2 ? '<div class="lg-sep"></div>' : "") + '<div class="lg-o' + (c === cur.lang ? " on" : "") + '" role="option" data-lg="' + esc(c) + '"><span class="ok">' + (c === cur.lang ? "✓" : "") + '</span>' +
        '<span class="lg-t"><span' + no(c) + '>' + esc(x.name) + '</span>' + (x.sub ? '<span class="lg-s"' + no(c) + '>' + esc(x.sub) + '</span>' : "") + '</span>' +
        (x.pct !== undefined ? '<span class="lg-p' + (x.pct < 100 ? " part" : "") + '">' + x.pct + '%</span>' : "") + '</div>';
    }).join("");
    var l = lgFind(cur.lang === "orca" ? I.orca : cur.lang);
    $("#lg-info").innerHTML = !l ? '<div class="lg-st"><div class="lg-s">English is built into Spoolio. Other languages come from translation files written by the community.</div></div>' :
      '<div class="lg-st"><div class="lg-h"><b translate="no">' + esc(l.name) + '</b><span>' + l.pct + '%</span></div><div class="lg-bar"><i style="width:' + l.pct + '%"></i></div>' +
      '<div class="lg-s">' + l.done + ' of ' + l.total + ' texts translated</div>' +
      '<div class="lg-f"><span>File</span><code translate="no">' + esc(l.code) + '.json</code></div>' +
      (l.by ? '<div class="lg-f"><span>Translated By</span><b translate="no">' + esc(l.by) + '</b></div>' : "") +
      (l.ver ? '<div class="lg-f"><span>For Spoolio</span><b translate="no">' + esc(l.ver) + '</b></div>' : "") + '</div>';
    $("#lg-hint").hidden = !l;
  }
  function sync(src) {
    lang();
    themes();
    $$("#th-grid .th").forEach(function (o) { o.classList.toggle("on", o.dataset.th === cur.theme); });
    $("#tb").style.display = cur.theme === "custom" ? "" : "none";
    KEYS.forEach(function (k) {
      var c = $('[data-c="' + k + '"]'), x = $('[data-hx="' + k + '"]');
      if (c !== src) c.value = cur.custom[k];
      if (x !== src) { x.value = cur.custom[k].toUpperCase(); x.classList.remove("bad"); }
    });
    var segv = { rad: String(cur.custom.radius), density: cur.density, cols: cur.cols, units: cur.units, wfmt: cur.wfmt };
    Object.keys(segv).forEach(function (n) { $$('input[name="th-' + n + '"]').forEach(function (i) { i.checked = i.value === segv[n]; i.parentNode.classList.toggle("on", i.checked); }); });
    $$(".sw-o").forEach(function (o) { o.classList.toggle("on", o.dataset.sw === cur.swatch); });
    $$("[data-show]").forEach(function (i) { i.checked = !!cur.show[i.dataset.show]; });
    $("#ac-motion").checked = cur.motion; $("#ac-cb").checked = cur.cb;
    $$("#fo-list .fo").forEach(function (o) { o.classList.toggle("on", o.dataset.f === cur.font); });
    $$("#ap-seg label").forEach(function (l) { var i = l.querySelector("input"); i.checked = +i.value === cur.size; l.classList.toggle("on", i.checked); });
    $$("#sz-row span").forEach(function (s) { s.classList.toggle("on", +s.dataset.z === cur.size); });
    apply(cur); prev();
  }
  function tab(t) {
    $$("#tabs-set button").forEach(function (b) { b.classList.toggle("on", b.dataset.st === t); });
    if (window.navOn) navOn(t === "appearance" ? "appearance" : "settings");
    if (window.glide) glide($("#tabs-set .tabs"));
    $("#view-settings").classList.toggle("ap-on", t === "appearance");
    window.scrollTo(0, 0);
  }
  window.__spoolioLook = function () { return cp(cur); };
  pane();
  $("#tabs-set").addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    if (!b.classList.contains("on")) pgIn($("#view-settings"), b.dataset.st === "general");
    tab(b.dataset.st);
  });
  var vs = $("#view-settings");
  vs.addEventListener("click", function (e) {
    var x, id = e.target.id;
    if ((x = e.target.closest(".fo"))) { cur.font = x.dataset.f; sync(); }
    if ((x = e.target.closest("[data-th]"))) { cur.theme = x.dataset.th; sync(); }
    if ((x = e.target.closest("[data-lo]"))) { cur.logo = x.dataset.lo; sync(); }
    if ((x = e.target.closest("[data-from]"))) { cur.custom = cp(P[x.dataset.from]); cur.theme = "custom"; sync(); }
    if ((x = e.target.closest(".sw-o"))) { cur.swatch = x.dataset.sw; sync(); }
    if (id === "ap-reset") { cur.font = "def"; cur.size = 100; sync(); }
    if (id === "tb-reset") { cur.custom = cp(P.dark); sync(); }
    if (id === "ap-all") { var lg = cur.lang; cur = cp(DEF); cur.lang = lg; sync(); }
    if (id === "tb-copy") copy();
    if (id === "tb-paste") { $("#tb-pbox").hidden = false; $("#tb-code").value = ""; $("#tb-code").focus(); }
    if (id === "tb-apply") paste($("#tb-code").value);
    if (e.target.closest("#lg-btn")) { $("#lg-menu").hidden = !$("#lg-menu").hidden; return; }
    if ((x = e.target.closest("[data-lg]"))) { cur.lang = x.dataset.lg; $("#lg-menu").hidden = true; sync(); }
    if (id === "lg-help") bridge.postMessage({ type: "translate" });
  });
  document.addEventListener("click", function (e) { var m = $("#lg-menu"); if (m && !m.hidden && !e.target.closest("#lg-dd")) m.hidden = true; });
  vs.addEventListener("input", function (e) {
    var k = e.target.dataset.c || e.target.dataset.hx; if (!k) return;
    var v = e.target.value.trim(); if (v[0] !== "#") v = "#" + v;
    var ok = /^#[0-9a-f]{6}$/i.test(v); e.target.classList.toggle("bad", !ok);
    if (!ok) return;
    cur.custom[k] = v.toLowerCase(); cur.theme = "custom"; sync(e.target);
  });
  vs.addEventListener("change", function (e) {
    var n = e.target.name || "", sh = e.target.dataset.show;
    if (n === "ap-size") { cur.size = +e.target.value; sync(); }
    if (n.indexOf("th-") === 0) { var k = n.slice(3), v = e.target.value; if (k === "rad") { cur.custom.radius = +v; cur.theme = "custom"; } else cur[k] = v; sync(); }
    if (sh) { cur.show[sh] = e.target.checked; sync(); }
    if (e.target.id === "ac-motion") { cur.motion = e.target.checked; sync(); }
    if (e.target.id === "ac-cb") { cur.cb = e.target.checked; sync(); }
  });
  bridge.onMessage(function (d) {
    if (!d || d.type !== "show_view") return;
    var on = d.view === "settings";
    $("#tabs-set").classList.toggle("view-hidden", !on);
    if (d.appearance) saved = d.appearance;
    cur = cp(saved);
    sync();
    if (on) tab((window.navTake && navTake()) || "general");
  });
  sync();
