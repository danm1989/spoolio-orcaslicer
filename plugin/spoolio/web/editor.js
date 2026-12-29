
  var D = null, spools = [], canEdit = false, seen = {}, cat = { q: null, items: [], busy: false }, ct;
  var mode, step, S, M, src, q, pick, unlock, ams, cur, ask, used, mw, cu, busy, err, auto, raw0, og = "fil", onw = { sc: "*", k: "", v: "", q: "", t: "", o: false }, osv = "cal", ovs = "*", ovm = {}, tmsg, tseen = {}, mx = { k: "flow", p: "*", e: "" };
  var RF = '<div class="spool-rfid"><span>RFID</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="5" cy="19" r="1.8" fill="currentColor" stroke="none"></circle><path d="M5,14 A5,5 0 0 1 10,19"></path><path d="M5,10.5 A8.5,8.5 0 0 1 13.5,19"></path><path d="M5,7 A12,12 0 0 1 17,19"></path></svg></div>';
  var nv = function (a, b) { return a == null || a === "" ? (b == null ? "" : b) : a; };
  var r1 = function (n) { return Math.round(n * 10) / 10; };
  var r2 = function (n) { return typeof n === "number" ? Math.round(n * 100) / 100 : n; };
  var cl = function (n) { return typeof n === "number" ? Number(n.toPrecision(12)) : Array.isArray(n) ? n.map(cl) : n; };
  var g = function (n) { return (n === "" || n == null || isNaN(n)) ? "-" : r1(Number(n)).toLocaleString("en-GB") + " g"; };
  var hex = function (c) { c = String(c || "").replace("#", ""); return /^[0-9a-fA-F]{6}/.test(c) ? c.slice(0, 6).toUpperCase() : ""; };
  var dec = function (v) { if (typeof v !== "string") return v; try { return JSON.parse(v); } catch (e) { return v; } };
  var STEPS = {
    add: [["fil", "Filament", "🧵"], ["amt", "Amount", "⚖️"], ["sto", "Storage", "📍"], ["tag", "RFID & Extras", "🏷️"], ["rev", "Review", "✅"]],
    edit: [["amt", "Amount", "⚖️"], ["sto", "Storage", "📍"], ["tag", "RFID & Extras", "🏷️"], ["fil", "Filament", "🧵"], ["rev", "Review", "✅"]]
  };
  var TX = { flow: "filament_flow_ratio", pa: "pressure_advance", mvs: "filament_max_volumetric_speed", rlen: "filament_retraction_length", rspd: "filament_retraction_speed" };
  var TS = { flow: "Flow", pa: "PA", mvs: "MVS", rlen: "Retract", rspd: "Retract Speed" };
  var TKS = function () { return (D && D.tune && D.tune.keys) || []; };
  var tkey = function (k) { return Object.keys(TX).some(function (x) { return TX[x] === k; }); };
  var perSp = function () { return !!(D && D.tune && D.tune.per === "spool"); };
  var NZO = ["Standard", "High Flow", "TPU High Flow", "E3D High Flow", "Extra High Flow"];
  var NZL = NZO.slice().sort(function (a, b) { return b.length - a.length; });
  var EXT = ["Direct Drive", "Bowden"];
  var tpart = function (t) { var e = EXT.filter(function (x) { return t.indexOf(x) === 0; })[0] || ""; return [e, t.slice(e.length).trim()]; };
  var tfit = function (a, b) { a = tpart(a); b = tpart(b); return (!a[0] || a[0] === b[0]) && (!a[1] || a[1] === b[1]); };
  var tjoin = function (e, t) { return [e, t].filter(Boolean).join(" "); };
  var mboth = function (p) { var b = (D && D.tune && D.tune.both) || []; return p === "*" ? b.length > 0 : b.indexOf(p) >= 0; };
  function steps() {
    var s = STEPS[mode].slice();
    if (ofs()) s.splice(s.map(function (x) { return x[0]; }).indexOf("tag") + 1, 0, ["os", "OrcaSlicer Settings", "⚙️"]);
    return s;
  }
  document.body.insertAdjacentHTML("beforeend", '<div id="pc" hidden></div><div id="pt" hidden></div>');
  var pc = document.getElementById("pc"), pt = document.getElementById("pt"), tt;
  document.addEventListener("keydown", function (e) {
    var t = e.target;
    if (t.tagName !== "INPUT" || t.type !== "number" || e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1) return;
    var dec = /\./.test(t.getAttribute("step") || "");
    if (!/[0-9]/.test(e.key) && !(dec && e.key === "." && t.value.indexOf(".") < 0)) e.preventDefault();
  }, true);
  document.addEventListener("paste", function (e) {
    var t = e.target, x = e.clipboardData && e.clipboardData.getData("text");
    if (t.tagName !== "INPUT" || t.type !== "number" || x == null) return;
    if (!(/\./.test(t.getAttribute("step") || "") ? /^\s*\d*\.?\d*\s*$/ : /^\s*\d*\s*$/).test(x)) e.preventDefault();
  }, true);
  function toast(t) { clearTimeout(tt); pt.innerHTML = t; pt.hidden = false; tt = setTimeout(function () { pt.hidden = true; }, 4000); }
  var fields = function () { return (D && D.fields || []).filter(function (f) { return f.key !== "tag"; }); };
  function fils() {
    if (D && D.filaments) return D.filaments;
    var o = {}, a = [];
    spools.forEach(function (s) {
      var f = s.filament || {};
      if (f.id == null || o[f.id]) return;
      o[f.id] = 1;
      a.push({ id: f.id, v: (f.vendor || {}).name || "", n: f.name || "", m: f.material || "", c: hex(f.color_hex), w: f.weight, sw: f.spool_weight, d: f.density, dia: f.diameter, e: f.settings_extruder_temp, b: f.settings_bed_temp });
    });
    return a;
  }
  var cnt = function (fid) { return spools.filter(function (s) { return (s.filament || {}).id === fid; }).length; };
  function blank() {
    return { fid: null, ext_id: "", name: "", vendor: "", material: "", color_hex: "", diameter: 1.75, density: 1.24, ext: "", bed: "",
      initial_weight: 1000, spool_weight: 250, remaining_weight: 1000, location: "", lot_nr: "", price: "", comment: "", tag: "", extra: {}, dried: "", dry_days: "", dd0: "",
      of: {}, os: {}, of0: {} };
  }
  function osm(ex) {
    var v = dec(dec((ex || {}).orca_settings)), o = {};
    if (v && typeof v === "object") Object.keys(v).forEach(function (sc) {
      var m = v[sc], x = {};
      if (m && typeof m === "object") Object.keys(m).forEach(function (k) {
        var t = typeof m[k];
        if (t === "string" || t === "number") x[k] = String(m[k]); else if (t === "boolean") x[k] = m[k] ? "1" : "0";
      });
      if (Object.keys(x).length) o[sc] = x;
    });
    return o;
  }
  var cp = function (o) { return JSON.parse(JSON.stringify(o || {})); };
  var ofs = function () { return !!(D && D.fs); };
  var ow = function () { return perSp() && og === "spool" ? "os" : "of"; };
  var oid = function () { return ow() === "os" ? "spool:" + cur : "filament:" + S.fid; };
  var has = function (k) { return ((D && D[k]) || []).indexOf(oid()) >= 0; };
  var SZRX = /^(?:(.*?)[\s@(]+)?(\d+\.\d+|\d+(?=\s*mm))\s*(?:mm)?\s*(?:nozzle)?\)?$/i;
  function opar(sc) {
    var s = String(sc).trim(), ps = (D && D.tune && D.tune.printers) || [], t = "";
    var isp = function (x) { return ps.some(function (p) { return p.toLowerCase() === x.toLowerCase(); }); };
    if (s === "*") return { p: "", po: "", s: "", t: "" };
    if (isp(s)) return { p: s.toLowerCase(), po: s, s: "", t: "" };
    [NZL, EXT].forEach(function (ns) {
      if (!isp(s)) ns.some(function (n) {
        var i = s.length - n.length;
        if (i < 0 || s.slice(i).toLowerCase() !== n.toLowerCase() || (i && !/[ @(\-]/.test(s.charAt(i - 1)))) return false;
        t = tjoin(n, t); s = s.slice(0, i).replace(/[ @(\-]+$/, ""); return true;
      });
    });
    if (!s) return { p: "", po: "", s: "", t: t };
    if (isp(s)) return { p: s.toLowerCase(), po: s, s: "", t: t };
    var m = SZRX.exec(s);
    if (m) return { p: (m[1] || "").trim().toLowerCase(), po: (m[1] || "").trim(), s: String(parseFloat(m[2])), t: t };
    return { p: s.toLowerCase(), po: s, s: "", t: t };
  }
  var orank = function (x) { var t = tpart(x.t); return (x.s ? 8 : 0) + (x.p ? 4 : 0) + (t[0] ? 2 : 0) + (t[1] ? 1 : 0); };
  function osc(sc) {
    if (sc === "*") return [0, "All Printers"];
    var x = opar(sc), nz = [x.s ? x.s + "mm" : "", x.t].filter(Boolean).join(" ");
    return [orank(x), x.po ? x.po + (nz ? " · " + nz + " Nozzle" : " Only") : nz + " Nozzle"];
  }
  var mcols = function (p) { var t = (D && D.tune) || {}; return p === "*" ? (t.nozzles || []) : ((t.pnz || {})[p] || []); };
  var mrows = function (p) { var t = (D && D.tune) || {}; return p === "*" ? (t.sizes || []) : ((t.psz || {})[p] || []); };
  function mfind(o, p, sz, t) {
    var pl = p === "*" ? "" : p.toLowerCase();
    return Object.keys(o).filter(function (sc) { var x = opar(sc); return x.p === pl && x.s === sz && x.t === t; })[0];
  }
  var mget = function (o, p, sz, t, k) { var sc = mfind(o || {}, p, sz, t); return sc && o[sc][k] != null ? o[sc][k] : ""; };
  function mset(o, p, sz, t, k, v) {
    var sc = mfind(o, p, sz, t) || ([p === "*" ? "" : p, sz ? sz + "mm" : "", t].filter(Boolean).join(" ") || "*");
    if (v === "") {
      if (!o[sc]) return;
      delete o[sc][k];
      if (k === "pressure_advance" && o[sc].enable_pressure_advance === "1") delete o[sc].enable_pressure_advance;
      if (!Object.keys(o[sc]).length) delete o[sc];
      return;
    }
    o[sc] = o[sc] || {}; o[sc][k] = v;
    if (k === "pressure_advance") o[sc].enable_pressure_advance = "1";
  }
  function mfb(w, p, sz, t, k) {
    var pl = p === "*" ? "" : p.toLowerCase(), best = null, br = -1;
    (w === "os" ? [[S.of, 0], [S.os, 0.5]] : [[S.of, 0.5]]).forEach(function (mp) {
      var o = mp[0] || {}, own = mp[1] === 0.5;
      Object.keys(o).forEach(function (sc) {
        if (!o[sc][k]) return;
        var x = opar(sc);
        if ((x.p && x.p !== pl) || (x.s && x.s !== sz) || (x.t && !tfit(x.t, t))) return;
        if (own && x.p === pl && x.s === sz && x.t === t) return;
        var r = orank(x) + mp[1];
        if (r >= br) { br = r; best = o[sc][k]; }
      });
    });
    return best == null ? "Base Preset" : isnil(best) ? "Printer's value" : best;
  }
  var oscs = function (o) { return Object.keys(o).sort(function (a, b) { var x = osc(a), y = osc(b); return x[0] - y[0] || (a < b ? -1 : 1); }); };
  var olab = function (k) { return (D && D.fsn && D.fsn[k]) || k.split("_").map(function (w) { return w.charAt(0).toUpperCase() + w.slice(1); }).join(" ").replace("Gcode", "G-code"); };
  var SB = { q: null, vals: {}, map: {}, pvals: {}, pmap: {}, proc: {} };
  var olong = function (v) { return /\\n/.test(v) || v.length > 60; };
  function oshow(v) {
    var t = String(v || "");
    if (/^".*"$/.test(t)) t = t.slice(1, -1);
    var n = t.split("\\n").filter(function (x) { return x.trim(); }).length;
    return olong(v) ? n + (n === 1 ? " line" : " lines") : t;
  }
  function oscOpts() {
    var ps = (D && D.tune && D.tune.printers) || [], sz = (D && D.tune && D.tune.sizes) || [], a = [["*", "All Printers"]];
    ps.forEach(function (p) { a.push([p, p + " Only"]); });
    sz.forEach(function (n) { a.push([n + "mm", n + "mm Nozzle"]); });
    ps.forEach(function (p) { sz.forEach(function (n) { a.push([p + " " + n + "mm", p + " · " + n + "mm Nozzle"]); }); });
    return a;
  }
  function fillX() {
    fields().forEach(function (f) {
      if (!(f.key in S.extra)) {
        var v = cl(dec((raw0 || {})[f.key]));
        if (v == null) v = f.type === "boolean" ? false : "";
        S.extra[f.key] = v;
        if (M) M.extra[f.key] = v;
      }
    });
  }
  function fromFil(f, how) {
    S.fid = how === "mine" ? f.id : null; S.ext_id = how === "cat" ? f.x : "";
    S.name = f.n || ""; S.vendor = f.v || ""; S.material = f.m || ""; S.color_hex = hex(f.c);
    S.diameter = cl(nv(f.dia, 1.75)); S.density = cl(nv(f.d, 1.24)); S.ext = cl(nv(f.e)); S.bed = cl(nv(f.b));
    S.initial_weight = r2(nv(f.w, 1000)); S.spool_weight = r2(nv(f.sw, 250));
    if (!used) S.remaining_weight = S.initial_weight;
    if (ams) S.remaining_weight = ams.pct == null ? S.initial_weight : Math.round(S.initial_weight * ams.pct / 100);
    pick = how + ":" + (how === "mine" ? f.id : how === "cat" ? f.x : f.n);
    S.of = cp(how === "mine" ? f.os : null); S.of0 = cp(S.of); ovm = {};
    S.dry_days = how === "mine" && f.dd ? f.dd : ""; S.dd0 = S.dry_days;
  }
  function load() { orca.postMessage({ type: "editor" }); }
  function find(qq) { cat.busy = true; cat.q = qq; orca.postMessage({ type: "catalogue", q: qq }); }
  function reset() { step = 0; mw = null; cu = ""; ask = ""; busy = false; err = ""; auto = null; ams = null; q = ""; pick = ""; raw0 = {}; tmsg = ""; og = "fil"; onw = { sc: "*", k: "", v: "", q: "", t: "", o: false }; osv = "cal"; ovs = "*"; ovm = {}; }
  function openAdd() { reset(); mode = "add"; S = blank(); M = null; src = "mine"; unlock = true; used = false; cur = null; fillX(); load(); draw(); }
  function openEdit(s) {
    reset();
    var f = s.filament || {};
    mode = "edit"; cur = s.id; unlock = false; used = "use"; raw0 = s.extra || {};
    S = { fid: f.id, ext_id: "", name: f.name || "", vendor: (f.vendor || {}).name || "", material: f.material || "", color_hex: hex(f.color_hex),
      diameter: cl(nv(f.diameter)), density: cl(nv(f.density)), ext: cl(nv(f.settings_extruder_temp)), bed: cl(nv(f.settings_bed_temp)),
      initial_weight: r2(nv(s.initial_weight, f.weight)), spool_weight: r2(nv(s.spool_weight, f.spool_weight)), remaining_weight: r2(nv(s.remaining_weight)),
      location: s.location || "", lot_nr: s.lot_nr || "", price: r2(nv(s.price)), comment: s.comment || "",
      tag: String(nv(dec(raw0.tag))), extra: {}, dried: String(dec(raw0.last_dried) || "").slice(0, 10), dry_days: ddays(f.extra), use: D ? (D.use[s.id] || []).slice() : null, of: osm(f.extra), os: osm(s.extra) };
    if (sw()) used = "mw";
    M = JSON.parse(JSON.stringify(S)); fillX(); load(); draw();
  }
  window.__spoolioEdit = function (s) { if (s) openEdit(s); else openAdd(); };
  function ddays(ex) { var n = parseInt(dec((ex || {}).dry_days), 10); return n > 0 ? n : ""; }
  var dfmt = function (v) { var t = Date.parse(v + "T12:00:00"); return t ? new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : v; };
  function pDry() {
    var c = M && !same(S.dried, M.dried) ? "chg" : "", n = Number(S.dry_days) || 0, t = Date.parse(S.dried + "T12:00:00"), nt = "";
    if (t && n) { var due = new Date(t + n * 86400000).toLocaleDateString("en-GB", { day: "numeric", month: "short" }); nt = "Dry again by " + due + " (" + (S.material ? S.material + ", every " : "every ") + n + " days)."; }
    else nt = n ? "Every " + n + " days for this filament." : "Set Dry Every on the filament to see when it's due again.";
    return '<div style="margin-top:14px" class="' + c + '"><label class="fl">Last Dried</label><div class="drow"><div class="in"><input type="date" data-k="dried" value="' + esc(S.dried) + '"></div>' +
      '<button type="button" class="sb pri" data-a="dried-now">Dried Today</button>' + (S.dried ? '<button type="button" class="sb" data-a="dried-clear">Clear</button>' : "") + '</div><div class="note">' + esc(nt) + '</div></div>';
  }
  var LBL = { name: "Name", vendor: "Manufacturer", material: "Material", color_hex: "Colour", diameter: "Diameter", density: "Density", ext: "Nozzle Temp", bed: "Bed Temp",
    initial_weight: "Filament Weight", spool_weight: "Empty Spool", remaining_weight: "Remaining", location: "Location", lot_nr: "Lot Number", price: "Price", comment: "Note", tag: "RFID Tag", use: "Use With",
    dried: "Last Dried", dry_days: "Dry Every" };
  var unit = function (k) { return { initial_weight: " g", spool_weight: " g", remaining_weight: " g", price: " " + (D ? D.cur : "€"), diameter: " mm", density: " g/cm³", ext: " °C", bed: " °C", dry_days: " days" }[k] || ""; };
  var FILK = ["name", "vendor", "material", "color_hex", "diameter", "density", "ext", "bed"];
  var SPK = ["remaining_weight", "initial_weight", "spool_weight", "location", "lot_nr", "price", "comment"];
  var STEPK = { amt: ["remaining_weight", "initial_weight", "spool_weight"], sto: ["location", "lot_nr", "price", "comment", "use", "dried"], tag: ["tag"], fil: FILK.concat(["dry_days"]) };
  var same = function (a, b) { return JSON.stringify(a == null ? "" : a) === JSON.stringify(b == null ? "" : b) || String(a) === String(b); };
  function fmt(k, v) {
    if (k === "use") return useTxt(v);
    if (v === "" || v == null || (Array.isArray(v) && !v.join(""))) return "Empty";
    if (k === "color_hex") return "#" + String(v).toUpperCase();
    if (k === "dried") return dfmt(v);
    if (typeof v === "boolean") return v ? "Yes" : "No";
    if (Array.isArray(v)) return v.join(" - ");
    return String(v) + unit(k);
  }
  function diffs() {
    if (!M) return [];
    var d = [];
    Object.keys(LBL).forEach(function (k) { if (!same(S[k], M[k])) d.push({ k: k, l: LBL[k], o: fmt(k, M[k]), n: fmt(k, S[k]), fil: FILK.indexOf(k) >= 0 || k === "dry_days" }); });
    fields().forEach(function (f) { if (!same(S.extra[f.key], M.extra[f.key])) d.push({ k: "x:" + f.key, l: f.name, o: fmt("", M.extra[f.key]), n: fmt("", S.extra[f.key]) }); });
    if (ofs()) (perSp() ? ["of", "os"] : ["of"]).forEach(function (w) {
      var a = S[w] || {}, b = M[w] || {}, tl = w === "os" ? " (This Spool)" : "";
      Object.keys(a).concat(Object.keys(b)).filter(function (x, i, z) { return z.indexOf(x) === i; }).forEach(function (sc) {
        var x = a[sc] || {}, y = b[sc] || {};
        Object.keys(x).concat(Object.keys(y).filter(function (k) { return !(k in x); })).forEach(function (k) {
          if ((x[k] || "") !== (y[k] || "")) d.push({ k: "o:" + w + ":" + sc + "|" + k, l: slab(k) + " (" + osc(sc)[1] + ")" + tl, o: y[k] ? oval(k, y[k]) : "Base Preset", n: x[k] ? oval(k, x[k]) : "Removed", fil: w === "of" });
        });
      });
    });
    return d;
  }
  var chgStep = function (id) { var ks = STEPK[id] || []; return diffs().some(function (x) { return ks.indexOf(x.k) >= 0 || (id === "tag" && x.k.indexOf("x:") === 0) || (id === "os" && x.k.indexOf("o:") === 0); }); };
  function sum(id) {
    if (id === "fil") return S.name ? S.name : "Not Chosen Yet";
    if (id === "amt") return g(S.remaining_weight) + " Left";
    if (id === "sto") return (S.location || "No Location") + (S.dried ? " · Dried " + dfmt(S.dried).replace(/ \d{4}$/, "") : "");
    if (id === "tag") return S.tag ? "Tag " + S.tag.slice(0, 8) + "…" : "No Tag";
    if (id === "os") {
      if (has("bad")) return "Can't Read";
      var on = 0, oo = S[ow()] || {}, st = oo["*"] || {};
      Object.keys(oo).forEach(function (sc) { on += Object.keys(oo[sc]).filter(function (k) { return k !== "enable_pressure_advance" && oo[sc][k] !== ""; }).length; });
      var a = TKS().filter(function (t) { return !!st[t.key] && !isnil(st[t.key]); }).map(function (t) { return TS[t.k] + " " + st[t.key]; }).slice(0, 2);
      return a.length ? a.join(" · ") + (on > a.length ? " +" + (on - a.length) : "") : on ? plural(on, "Setting") : "None Saved";
    }
    if (id === "rev") return mode === "edit" ? (diffs().length ? diffs().length + " to Save" : "No Changes") : "Check and Add";
  }
  var ok = function (id) { return id !== "fil" || !!String(S.name).trim(); };
  function inp(k, u, o) {
    o = o || {};
    var ch = M && !same(S[k], M[k]);
    return '<div class="' + (ch ? "chg" : "") + '"' + (o.span ? ' style="grid-column:span ' + o.span + '"' : "") + '><label class="fl">' + (o.l || LBL[k]) + (o.rf ? RF : "") + '</label><div class="in"><input data-k="' + k + '" value="' + esc(k === "color_hex" ? String(S[k]).toUpperCase() : S[k]) + '"' +
      (o.dis ? " disabled" : "") + (o.ph ? ' placeholder="' + o.ph + '"' : "") + (o.list ? ' list="' + o.list + '"' : "") + (o.cls ? ' class="' + o.cls + '"' : "") +
      (u ? ' style="padding-right:' + (16 + u.length * 7) + 'px"' : "") + '>' + (u ? '<span class="u">' + u + '</span>' : "") + '</div></div>';
  }
  function card() {
    var col = "#" + (S.color_hex || "555555"), rem = Number(S.remaining_weight), ini = Number(S.initial_weight) || 1, pct = Math.max(0, Math.min(100, Math.round(rem / ini * 100)));
    return '<div class="spool-card">' + (S.vendor ? '<div class="spool-tag"><svg viewBox="0 0 12 12" fill="currentColor"><rect x="0" y="0" width="5" height="5" rx="1"></rect><rect x="7" y="0" width="5" height="5" rx="1"></rect><rect x="0" y="7" width="5" height="5" rx="1"></rect><rect x="7" y="7" width="5" height="5" rx="1"></rect></svg><span>' + esc(S.vendor) + '</span></div>' : "") +
      '<div class="spool-body"><div class="spool-swatch-col"><div class="spool-swatch" style="background:' + col + '"></div>' + (S.tag ? RF : "") + '</div><div class="spool-main"><div class="spool-top"><div class="spool-title">' + esc(S.name || "New Spool") + '</div>' +
      '<div class="spool-weight"><span class="spool-pct">' + pct + '% ·</span>' + g(rem) + '</div></div>' +
      '<div class="spool-bar-track"><div class="spool-bar-fill" style="width:' + pct + '%;background:' + col + '"></div></div>' +
      '<div class="spool-subtitle"><span class="sub-text">' + esc(S.material || "-") + ' · ' + col.toUpperCase() + ' · ' + esc(S.diameter) + 'mm' + (S.location ? ' · ' + esc(S.location) : "") + '</span></div></div></div></div>';
  }
  var amsTxt = function () { return esc(ams.printer + " · " + ams.where); };
  function pFil() {
    if (mode === "edit") {
      var n = cnt(S.fid);
      return '<div class="note' + (unlock ? " amb" : "") + ' lock" style="margin:0 0 14px">' + (unlock ? "⚠️ Applies to " + plural(n, "spool") + "." :
        "🔒 Shared filament fields.") + (unlock ? "" : '<button class="sb" data-a="unlock">Edit Filament</button>') + '</div>' + filForm(!unlock);
    }
    var h = ams ? '<div class="ams"><span class="d" style="background:#' + (ams.c || "555555") + '"></span><span><b>✓ Filled In From ' + amsTxt() + '</b></span></div>' : "";
    h += '<div class="seg">' + [["mine", "My Filaments"], ["cat", "Spoolman Catalogue"], ["new", "New Filament"]].map(function (x) { return '<button data-src="' + x[0] + '" class="' + (src === x[0] ? "on" : "") + '">' + x[1] + '</button>'; }).join("") + '</div>';
    if (src === "new") return h + filForm(false);
    var rows, empty = "Nothing matches. Try the Catalogue or add a new filament.";
    if (src === "mine") {
      rows = fils().map(function (f) { var c = cnt(f.id); return { k: "mine:" + f.id, c: f.c, n: f.n, s: [f.v, f.m, plural(c, "Spool")].filter(Boolean).join(" · "), f: f }; });
      rows = rows.filter(function (r) { return !q || (r.n + " " + r.s).toLowerCase().indexOf(q.toLowerCase()) >= 0; });
    } else {
      if (cat.q !== q && !cat.busy && !ct) find(q);
      rows = cat.items.map(function (f) { return { k: "cat:" + f.x, c: f.c, n: f.n, s: [f.v, f.m, f.w ? f.w + " g" + (f.sw ? " on a " + f.sw + " g Spool" : "") : ""].filter(Boolean).join(" · "), f: f }; });
      if (cat.busy) empty = "Searching…"; else if (cat.err) empty = esc(cat.err);
    }
    h += '<div class="in srch"><input data-q="1" value="' + esc(q) + '" placeholder="' + (src === "mine" ? "Search Your Filaments" : "Search the Catalogue, e.g. Polymaker PLA") + '"></div>';
    h += '<div class="ls">' + (rows.length ? rows.map(function (r, i) { return '<div class="li' + (pick === r.k ? " on" : "") + '" data-pick="' + i + '"><span class="d" style="background:#' + (r.c || "555555") + '"></span><span>' + esc(r.n) + '<small>' + esc(r.s) + '</small></span><i>' + (pick === r.k ? "Selected" : "Choose") + '</i></div>'; }).join("") : '<div class="li"><span>' + empty + '</span></div>') + '</div>';
    if (src === "cat" && cat.more) h += '<div class="note">Showing the First 60. Type More to Narrow It Down.</div>';
    pFil.rows = rows;
    return h;
  }
  function filForm(dis) {
    var col = "#" + (S.color_hex || "555555");
    return '<div class="f3">' + inp("name", "", { dis: dis, span: 2, ph: "e.g. PLA Matte - Black" }) +
      inp("vendor", "", { dis: dis, list: "pc-vend", ph: "Pick or Type a New One" }) +
      inp("material", "", { dis: dis, list: "pc-mats", ph: "PLA" }) +
      '<div class="' + (M && !same(S.color_hex, M.color_hex) ? "chg" : "") + '"><label class="fl">Colour</label><div class="col"><span class="sw" style="background:' + col + '"></span><div class="in" style="flex:1"><input data-k="color_hex" value="' + esc(String(S.color_hex).toUpperCase()) + '"' + (dis ? " disabled" : "") + ' placeholder="000000"></div></div></div>' +
      inp("diameter", "mm", { dis: dis }) + inp("density", "g/cm³", { dis: dis }) + inp("ext", "°C", { dis: dis }) + inp("bed", "°C", { dis: dis }) + inp("dry_days", "days", { dis: dis, ph: "Optional" }) + '</div>' +
      '<datalist id="pc-vend">' + (D ? D.vendors : []).map(function (v) { return '<option value="' + esc(v) + '">'; }).join("") + '</datalist><datalist id="pc-mats"><option value="PLA"><option value="PETG"><option value="ABS"><option value="ASA"><option value="TPU"><option value="PA"><option value="PC"></datalist>';
  }
  function sw() { var v = Number(S.spool_weight); return S.spool_weight !== "" && v > 0 ? v : 0; }
  function fromMw() {
    var w = sw(), ini = Number(S.initial_weight) || 0; if (mw == null || !w) return;
    var r = Math.max(0, mw - w); S.remaining_weight = r2(ini > 0 ? Math.min(ini, r) : r);
  }
  function pAmt() {
    var rem = Number(S.remaining_weight), ini = Number(S.initial_weight), col = "#" + (S.color_hex || "555555"), h = "", w = sw();
    var opts = mode === "add" ? [[false, "New and Sealed"], ["mw", "Measured Weight"], ["use", "Grams Used"]] : [["mw", "Measured Weight"], ["use", "Grams Used"]];
    h += '<div class="seg">' + opts.map(function (x) { var off = x[0] === "mw" && !w && used !== "mw"; return '<button data-used="' + x[0] + '" class="' + (used === x[0] ? "on" : "") + '"' + (off ? ' disabled title="Needs the empty spool weight"' : "") + '>' + x[1] + '</button>'; }).join("") + '</div>';
    var ch = M && !same(S.remaining_weight, M.remaining_weight) ? "chg" : "";
    var main = used === "use" ? '<div class="' + ch + '"><label class="fl">Consume Amount</label><div class="in"><input data-k="usedg" value="' + esc(cu) + '" placeholder="0" style="padding-right:24px"><span class="u">g</span></div></div>'
      : used === "mw" ? '<div class="' + ch + '"><label class="fl">Measured Weight</label><div class="in"><input data-k="mw" value="' + (w ? (mw != null ? mw : r2(rem + w)) : "") + '"' + (w ? "" : ' disabled placeholder="-"') + ' style="padding-right:24px"><span class="u">g</span></div></div>'
      : (mode === "add" && !used) ? '<div><label class="fl">Remaining</label><div class="in"><input value="' + esc(S.initial_weight) + '" disabled style="padding-right:24px"><span class="u">g</span></div></div>'
      : inp("remaining_weight", "g");
    h += '<div class="f3">' + main + inp("initial_weight", "g", { l: "Filament Weight" }) + inp("spool_weight", "g", { l: "Empty Spool Weight" }) + '</div>';
    h += '<div class="meter"><i style="width:' + Math.max(0, Math.min(100, rem / (ini || 1) * 100)) + '%;background:' + col + '"></i></div>';
    h += used === "mw" && w ? '<div class="calc"><b>' + g(mw != null ? mw : rem + w) + '</b> on the scale − ' + g(w) + ' empty spool = <b>' + g(rem) + '</b> Left of ' + g(ini) + '</div>'
      : '<div class="calc"><b>' + g(rem) + '</b> Left of ' + g(ini) + ' · ' + g(ini - rem) + ' Used</div>';
    if (used === "mw" && !w) h += '<div class="note amb">Enter the empty spool weight to work out what\'s left from the scale.</div>';
    else if (used === "mw" && mw != null && mw < w) h += '<div class="note amb">That\'s lighter than the empty spool, so it saves as 0 g left. Check the empty spool weight.</div>';
    else if (used === "mw" && mw != null && ini > 0 && mw - w > ini) h += '<div class="note amb">That\'s heavier than a full spool, so it saves as ' + g(ini) + ' left. Check the filament and empty spool weights.</div>';
    else if (used === "mw") h += '<div class="note">Total weight of the spool + remaining filament, as read from a scale.</div>';
    else if (used === "use") h += '<div class="note">Positive consumes filament, negative adds it back.</div>';
    if (!w && used !== "mw") h += '<div class="note">Measured weight is only available if the spool weight is set.</div>';
    return h;
  }
  function useTxt(v) {
    if (!v || !v.length) return "Automatic";
    var ps = D ? D.use_printers : [];
    return v.map(function (i) { var p = ps.filter(function (x) { return x.id === i; })[0]; return p ? p.name : i; }).join(", ");
  }
  function pUse() {
    var ps = D ? D.use_printers : [];
    if (!ps.length || S.use == null) return "";
    var c = M && !same(S.use, M.use) ? "chg" : "";
    var chip = function (id, name, on) { return '<button type="button" class="uc' + (on ? " on" : "") + '" data-use="' + esc(id) + '">' + esc(name) + '</button>'; };
    return '<div style="margin-top:14px" class="' + c + '"><label class="fl">Use With</label><div class="ucs">' + chip("", "Automatic", !S.use.length) +
      ps.map(function (p) { return chip(p.id, p.name, S.use.indexOf(p.id) >= 0); }).join("") + '</div>' +
      '<div class="note">Picks which printers get an OrcaSlicer preset for this spool. Automatic follows the printer it\'s loaded in, or all your printers when it isn\'t loaded.</div></div>';
  }
  function pSto() {
    var locs = []; spools.forEach(function (x) { if (x.location && locs.indexOf(x.location) < 0) locs.push(x.location); });
    return '<div class="f3">' + inp("location", "", { list: "pc-locs", ph: "e.g. Shelf" }) + inp("lot_nr", "", { ph: "Optional" }) + inp("price", (D ? D.cur : "€"), { ph: "Optional" }) + '</div>' +
      '<datalist id="pc-locs">' + locs.map(function (l) { return '<option value="' + esc(l) + '">'; }).join("") + '</datalist>' +
      '<div style="margin-top:14px" class="' + (M && !same(S.comment, M.comment) ? "chg" : "") + '"><label class="fl">Note</label><textarea data-k="comment" placeholder="Optional">' + esc(S.comment) + '</textarea></div>' + pDry() + pUse();
  }
  function xf(f) {
    var val = S.extra[f.key], c = M && !same(val, M.extra[f.key]) ? "chg" : "", lb = '<label class="fl">' + esc(f.name) + '</label>';
    if (f.type === "boolean") return '<div class="' + c + '">' + lb + '<div class="tg" data-xb="' + esc(f.key) + '"><div class="tog' + (val ? " on" : "") + '"></div><span>' + (val ? "Yes" : "No") + '</span></div></div>';
    if (f.type === "choice" && !f.multi) return '<div class="' + c + '">' + lb + '<div class="in"><select data-x="' + esc(f.key) + '"><option value="">None</option>' + f.choices.map(function (o) { return '<option' + (o === val ? " selected" : "") + '>' + esc(o) + '</option>'; }).join("") + '</select></div></div>';
    var shown = Array.isArray(val) ? val.join(f.type.indexOf("range") > 0 ? " - " : ", ") : val;
    var ph = f.type.indexOf("range") > 0 ? "Min - Max" : f.multi ? f.choices.join(", ") : f.type === "datetime" ? "YYYY-MM-DD HH:MM" : "";
    return '<div class="' + c + '">' + lb + '<div class="in"><input data-x="' + esc(f.key) + '" value="' + esc(shown) + '" placeholder="' + esc(ph) + '"' + (f.unit ? ' style="padding-right:' + (16 + f.unit.length * 7) + 'px"' : "") + '>' + (f.unit ? '<span class="u">' + esc(f.unit) + '</span>' : "") + '</div></div>';
  }
  function xval(f, t) {
    if (f.type === "integer" || f.type === "float") { var n = parseFloat(t.replace(",", ".")); return t.trim() === "" ? "" : isNaN(n) ? t : (f.type === "integer" ? Math.round(n) : n); }
    if (f.type.indexOf("range") > 0) { var p = t.split(/\s+-\s+|\s*[–,;]\s*/).map(function (x) { var n = parseFloat(x); return isNaN(n) ? "" : n; }); return t.trim() === "" ? "" : [nv(p[0]), nv(p[1])]; }
    if (f.multi) return t.trim() === "" ? "" : t.split(",").map(function (x) { return x.trim(); }).filter(Boolean);
    return t;
  }
  function pTag() {
    var xs = fields();
    return '<div class="f2">' + inp("tag", "", { l: " ", rf: 1, cls: "mono", span: 2, ph: "Empty if the Spool Has No Tag" }) + '</div>' +
      (mode === "add" && ams ? '<div class="note">Read From ' + amsTxt() + '.</div>' : "") +
      '<div class="sep"></div><div class="xh">Your Spoolman Extra Fields</div>' +
      (!D ? '<div class="note">Loading…</div>' : xs.length ? '<div class="f2">' + xs.map(xf).join("") + '</div>' : '<div class="note">No extra fields set up in Spoolman.</div>');
  }
  function pMx() {
    var w = ow(), o = S[w], ps = (D && D.tune && D.tune.printers) || [];
    if ((D && D.tune && D.tune.legacy) || has("held")) return '<div class="xh">Calibrated Values</div><div class="note">Your tuning values are still in Spoolio\'s old tuning fields. Move them into OrcaSlicer Settings to edit them here. <a href="#" data-tm="open">Move Values</a></div><div class="sep"></div>';
    if (mx.p !== "*" && ps.indexOf(mx.p) < 0) mx.p = "*";
    if (!mboth(mx.p)) mx.e = "";
    var t = TKS().filter(function (x) { return x.k === mx.k; })[0] || TKS()[0];
    if (!t) return "";
    var cols = [""].concat(mcols(mx.p)), rows = [""].concat(mrows(mx.p));
    var seg = function (items, on, at) { return '<div class="seg">' + items.map(function (x) { return '<button data-' + at + '="' + esc(x[0]) + '" class="' + (on === x[0] ? "on" : "") + '">' + esc(x[1]) + '</button>'; }).join("") + '</div>'; };
    var cell = function (sz, c) {
      c = tjoin(mx.e, c);
      var v = mget(o, mx.p, sz, c, t.key), ch = M && v !== mget(M[w], mx.p, sz, c, t.key), nl = isnil(v);
      return '<div class="in' + (ch ? " chg" : "") + '"><input data-m="' + esc(sz + "|" + c) + '" value="' + esc(nl ? "" : v) + '" placeholder="' + esc(nl ? "Printer's value" : mfb(w, mx.p, sz, c, t.key)) + '"></div>';
    };
    var own = mx.e || !mboth(mx.p) ? [] : EXT.filter(function (e) {
      return Object.keys(o || {}).some(function (sc) { var x = opar(sc); return tpart(x.t)[0] === e && o[sc][t.key] != null && (mx.p === "*" ? !x.p : !x.p || x.p === mx.p.toLowerCase()); });
    });
    var by = rows.length > 1 && cols.length > 1 ? " by Nozzle Size and Type" : rows.length > 1 ? " by Nozzle Size" : cols.length > 1 ? " by Nozzle Type" : "";
    return seg(TKS().map(function (x) { return [x.k, x.l]; }), t.k, "mk") +
      (ps.length ? '<label class="fl">Printer</label>' + seg([["*", "All Printers"]].concat(ps.map(function (p) { return [p, p]; })), mx.p, "mp") : "") +
      (mboth(mx.p) ? '<label class="fl">Extruder</label>' + seg([["", "All Extruders"]].concat(EXT.map(function (e) { return [e, e]; })), mx.e, "me") : "") +
      '<label class="fl">' + esc(t.l) + (t.u ? " (" + esc(t.u) + ")" : "") + (mx.e ? " for " + mx.e : "") + by + '</label>' +
      '<div class="nz" style="grid-template-columns:minmax(90px,1fr) repeat(' + cols.length + ',minmax(0,1fr))"><div></div>' +
      cols.map(function (c, i) { return '<div class="hd' + (i ? "" : " a") + '">' + esc(c || (cols.length > 1 ? "All Nozzles" : "Value")) + '</div>'; }).join("") +
      rows.map(function (sz, i) { return '<div class="rl"' + (i ? "" : ' style="font-weight:600"') + '>' + esc(sz ? sz + "mm" : rows.length > 1 ? "All Sizes" : "") + '</div>' + cols.map(function (c) { return cell(sz, c); }).join(""); }).join("") + '</div>' +
      '<div class="note"><span>' + (mx.e ? "Fill in only what differs. An empty box uses the grey value: its nozzle size row first, then All Extruders." : "Fill in only what differs. An empty box uses the grey value: its nozzle size row first, then its nozzle type column, then the top-left box.") + '</span> <span>' +
      (mx.p === "*" ? "Pick a printer above for values that only apply to that printer." : "Values here only apply to " + esc(mx.p) + (mx.e ? "'s " + mx.e + " extruder" : "") + ".") + '</span>' +
      (own.length ? ' <b>' + (own.length > 1 ? "Direct Drive and Bowden have their own values." : own[0] + " has its own values.") + '</b>' : "") + '</div>' +
      '<div class="tfo" style="margin-top:12px"><button class="sb" data-a="tune-orca">Load From OrcaSlicer</button><span>' + esc(tmsg || "Fills in the boxes for the nozzle selected in OrcaSlicer, unsaved changes included.") + '</span></div>' +
      "";
  }
  function pOs() {
    var w = ow(), o = S[w] = S[w] || {}, h = "";
    if (perSp()) {
      h += '<label class="fl">Save Settings To</label><div class="seg">' + [["fil", S.name || "The Filament"], ["spool", "This Spool Only"]].map(function (x) { return '<button data-og="' + x[0] + '" class="' + (og === x[0] ? "on" : "") + '">' + esc(x[1]) + '</button>'; }).join("") + '</div>' +
        '<div class="note" style="margin:-4px 0 14px">' + (w === "os" ? "These override the filament's settings for this spool only." : "Shared by every spool of this filament.") + '</div>';
    }
    if (has("bad")) return h + '<div class="tm-warn"><span>' + (w === "os" ? "Spoolio can't read the OrcaSlicer Settings field in Spoolman for this spool, so it won't change it. Fix the field in Spoolman, then open this again."
      : "Spoolio can't read the OrcaSlicer Settings field in Spoolman for this filament, so it won't change it. Fix the field in Spoolman, then open this again.") + '</span></div>';
    var oth = function (sc) { return Object.keys(o[sc]).filter(function (k) { return !tkey(k) && !isov(k) && !(k === "enable_pressure_advance" && "pressure_advance" in o[sc] && o[sc][k] === "1"); }).sort(); };
    var nov = Object.keys(o).reduce(function (a, sc) { return a + ovks(o[sc]).length; }, 0);
    var scs = oscs(o).filter(function (sc) { return oth(sc).length; }), n = scs.reduce(function (a, sc) { return a + oth(sc).length; }, 0);
    h += '<div class="seg osw">' + [["cal", "Calibrated Values"], ["ovr", "Setting Overrides" + (nov ? " (" + nov + ")" : "")], ["set", "Other Settings" + (n ? " (" + n + ")" : "")]].map(function (x) { return '<button data-ov="' + x[0] + '" class="' + (osv === x[0] ? "on" : "") + '">' + x[1] + '</button>'; }).join("") + '</div>';
    if (osv === "cal") return h + pMx();
    sask();
    if (osv === "ovr") return h + pOv(w, o);
    h += '<label class="fl">Add a Setting</label>' + pPick(o);
    var ovany = Object.keys(o).some(function (sc) { return ovks(o[sc]).length; });
    if (!scs.length) return h + (onw.o || onw.k || ovany ? "" : '<div class="note">Nothing saved for this filament yet, so its presets use the base preset\'s values. Pick a setting above to change it. Settings you change in OrcaSlicer can be saved here too.</div>');
    h += '<div class="sep"></div>';
    scs.forEach(function (sc) {
      h += '<div class="xh">' + esc(osc(sc)[1]) + '</div><div class="ost">' + oth(sc).map(function (k) {
        var v = o[sc][k], id = sc + "|" + k, f = sdef(k), now = f && snow(f, sc), ro = f ? f.t === "text" ? sdec(v) == null : false : olong(v), ch = M && M[w] && (M[w][sc] || {})[k] !== v;
        return '<div class="osr' + (ch ? " chg" : "") + (f && f.t === "text" && !ro ? " wide" : "") + '"><div class="osl"><span>' + esc(slab(k)) + '</span><small>' + (now ? '<span>Base preset:</span> ' + now : f ? "" : esc(k)) + '</small></div>' +
          (ro ? '<div class="osv ro">' + esc(oshow(v)) + '</div>' : sctl(f, v, 'data-o="' + esc(id) + '"')) +
          '<button class="osx" data-a="os-rm" data-o="' + esc(id) + '" title="Remove">&#x2715;</button></div>';
      }).join("") + '</div>';
    });
    if (scs.length > 1) h += '<div class="note">The most specific one is used: printer and nozzle size first, then nozzle size, then printer, then All Printers.</div>';
    return h;
  }
  var isov = function (k) { var f = sdef(k); return !!f && f.p === "Setting Overrides"; };
  var isnil = function (v) { return v != null && scell(String(v)).join() === "nil"; };
  var ovks = function (m) { return Object.keys(m || {}).filter(function (k) { return isov(k) && m[k] !== "" && !isnil(m[k]); }); };
  var sceq = function (a, b) { a = opar(a); b = opar(b); return a.p === b.p && a.s === b.s && a.t === b.t; };
  function ovpick(f, x, map, vals) {
    var all = {}, sizes = false;
    Object.keys(map).forEach(function (p) {
      if (x.p && p.toLowerCase() !== x.p) return;
      var a = {};
      Object.keys(map[p]).forEach(function (z) {
        var v = (vals[map[p][z]] || {})[f.k];
        if (!x.s || !z || z === x.s) a[v == null || isnil(v) ? "" : scell(v).join()] = 1;
      });
      if (Object.keys(a).length > 1) sizes = true;
      Object.assign(all, a);
    });
    var a = Object.keys(all);
    return { a: a, v: a.length === 1 ? a[0] : "", t: a.length > 1 ? (sizes ? "Varies by nozzle size" : "Varies by printer") : "" };
  }
  // What a setting is with no override: the printer's value, or the process's for ironing.
  function ovoff(f, x) {
    if (f.g === "Ironing") { var v = (SB.proc || {})[f.k]; return { on: false, v: v && !isnil(v) && scell(v).length === 1 ? scell(v)[0] : "", t: "", from: ["Process's value"] }; }
    var p = ovpick(f, x, SB.pmap, SB.pvals);
    return { on: false, v: p.v, t: p.t, from: ["Printer's value"] };
  }
  // What a scope gets without a value of its own.
  function ovnow(w, o, f, sc) {
    var x = opar(sc), best = null, br = -1;
    (w === "os" ? [S.of, o] : [o]).forEach(function (m, i) {
      Object.keys(m || {}).forEach(function (s) {
        var y = opar(s);
        if (!m[s][f.k] || (m === o && s === sc) || (y.p && y.p !== x.p) || (y.s && y.s !== x.s) || (y.t && !(x.t && tfit(y.t, x.t)))) return;
        var r = orank(y) + i / 2;
        if (r >= br) { br = r; best = [m[s][f.k], m === o ? osc(s)[1] : ""]; }
      });
    });
    if (best) return isnil(best[0]) ? ovoff(f, x) : { on: true, v: best[0], t: "", from: best[1] ? ["Saved for", best[1]] : ["Saved for the filament"] };
    var b = ovpick(f, x, SB.map, SB.vals);
    if (b.a.length > 1) return { on: true, v: "", t: b.t, from: ["Base preset or printer"] };
    return b.a[0] ? { on: true, v: b.v, t: b.t, from: ["From the base preset"] } : ovoff(f, x);
  }
  function pOv(w, o) {
    // A saved scope keeps its own spelling, and one the list doesn't offer (a nozzle type) is added to it.
    var keys = Object.keys(o), saved = keys.filter(function (sc) { return Object.keys(o[sc]).some(function (k) { return isov(k) && o[sc][k] !== ""; }); });
    var opts = oscOpts().map(function (x) { return [keys.filter(function (sc) { return sceq(sc, x[0]); })[0] || x[0], x[1]]; });
    saved.concat([ovs]).forEach(function (sc) { if (!opts.some(function (x) { return x[0] === sc; })) opts.push([sc, osc(sc)[1]]); });
    var sets = ((D && D.sets) || []).filter(function (f) { return f.p === "Setting Overrides" && (shas(f) || keys.some(function (sc) { return f.k in o[sc]; })); }), grp = "";
    var sp = function (a) { return a.map(function (x) { return '<span>' + esc(x) + '</span>'; }).join(" "); };
    var h = '<div class="ovt"><label class="fl">Use For</label><div class="in"><select data-on="ovs">' + opts.map(function (x) { return '<option value="' + esc(x[0]) + '"' + (ovs === x[0] ? " selected" : "") + '>' + esc(x[1]) + '</option>'; }).join("") + '</select></div></div>' +
      '<div class="note">Tick a setting to override it for this filament, as in OrcaSlicer. Unticked settings show the value they use now.</div><div class="sep"></div>';
    sets.forEach(function (f) {
      if (f.g !== grp) { h += (grp ? "</div>" : "") + '<div class="xh">' + esc(f.g) + '</div><div class="ost">'; grp = f.g; }
      var own = (o[ovs] || {})[f.k], has = own != null, inh = ovnow(w, o, f, ovs), on = has ? !isnil(own) : inh.on;
      var now = has && !on ? ovoff(f, opar(ovs)) : inh, v = on && has ? own : now.v, ch = M && M[w] && (M[w][ovs] || {})[f.k] !== own;
      var num = f.t !== "bool" && f.t !== "enum";
      var list = on && [v, inh.v, ((M && M[w] && M[w][ovs]) || {})[f.k] || ""].some(function (x) { return scell(x).length > 1; });
      var why = !on || !has ? now.from : own === "" ? ["Set a value to save this"] : list ? [num ? "One value per nozzle, separated by commas" : "Varies by nozzle"] : [];
      var at = 'data-o="' + esc(ovs + "|" + f.k) + '"' + (f.t === "bool" ? "" : ' aria-label="' + esc(f.l) + '"') + (list && num ? ' data-list="1"' : "") + (on && !has && now.t ? ' placeholder="' + esc(now.t) + '"' : "");
      h += '<div class="osr ovr' + (on ? " on" : "") + (ch ? " chg" : "") + '"><input type="checkbox" id="ov-' + f.k + '" data-a="ov-tick" data-k2="' + f.k + '"' + (on ? " checked" : "") + '>' +
        '<div class="osl"><label for="ov-' + f.k + '">' + esc(f.l) + '</label>' + (why.length ? '<small>' + sp(why) + (on && !has && !num && now.t ? " · " + sp([now.t]) : "") + '</small>' : "") + '</div>' +
        (on ? sctl(f, v, at) : '<div class="in"><input disabled aria-label="' + esc(f.l) + '" value="' + esc(v ? sval(f, v).split(" / ").map(T).join(" / ") : T(now.t || "N/A")) + '"></div>') +
        (has && inh.on ? '<button class="osx" data-a="ov-rm" data-k2="' + f.k + '" title="Remove">&#x2715;</button>' : "<span></span>") + '</div>';
    });
    if (grp) h += "</div>";
    var more = oscs(o).filter(function (sc) { return sc !== ovs && ovks(o[sc]).length; });
    if (more.length) h += '<div class="note"><span>Overrides are also saved for:</span> ' + more.map(function (sc) { return '<b>' + esc(osc(sc)[1]) + '</b> (' + ovks(o[sc]).length + ')'; }).join(", ") + '</div>';
    return h;
  }
  function ovclick(a, k) {
    var w = ow(), o = S[w] = S[w] || {}, f = sdef(k), id = w + "|" + ovs + "|" + k, own = (o[ovs] || {})[k], inh = ovnow(w, o, f, ovs);
    var put = function (v) {
      if (v != null) (o[ovs] = o[ovs] || {})[k] = v;
      else if (o[ovs]) { delete o[ovs][k]; if (!Object.keys(o[ovs]).length) delete o[ovs]; }
    };
    if (a === "ov-rm") { delete ovm[id]; put(null); }
    else if (own != null ? !isnil(own) : inh.on) { ovm[id] = own; put(inh.on ? "nil" : null); }
    else {
      // Ticking again brings back what was typed or saved before, as OrcaSlicer does.
      var was = id in ovm ? ovm[id] : ((M && M[w] && M[w][ovs]) || {})[k];
      put(was != null && !isnil(was) ? was : inh.on ? null : inh.v);
    }
  }
  var sdef = function (k) { return ((D && D.sets) || []).filter(function (x) { return x.k === k; })[0]; };
  var slab = function (k) { var f = sdef(k); return f ? f.l : olab(k); };
  var sdec = function (v) { var m = /^"((?:[^"\\]|\\.)*)"$/.exec(v); return m ? m[1].replace(/\\(.)/g, function (_, c) { return c === "n" ? "\n" : c === "r" ? "" : c; }) : /["\\;]/.test(v) ? null : v; };
  function sput(k, v) {
    var f = sdef(k), t = f && f.t;
    if (t === "text") return v === "" ? "" : '"' + v.replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\n/g, "\\n") + '"';
    return t === "pct" && v.trim() !== "" ? v.split(",").map(function (c) { c = c.trim().replace("%", ""); return c && c !== "nil" ? c + "%" : c; }).join(",") : v;
  }
  var scell = function (v) { var a = v.replace(/"/g, "").split(/[,;]/).map(function (x) { return x.trim(); }); return a.every(function (x) { return x === a[0]; }) ? a.slice(0, 1) : a; };
  function sval(f, v) {
    if (f.t === "text") {
      var x = sdec(v), n = (x == null ? v.replace(/\\n/g, "\n") : x).split("\n").filter(function (l) { return l.trim(); }).length;
      return n ? n + (n === 1 ? " line" : " lines") : "Empty";
    }
    return scell(v).map(function (c) {
      if (c === "nil" || c === "") return f.g === "Ironing" ? "Process's value" : "Printer's value";
      if (f.t === "bool") return c === "1" ? "On" : "Off";
      if (c === "-1") return "Auto";
      if (f.t === "enum") return c.replace(/ Lift$/, "");
      if (f.t === "mix") return /%$/.test(c) ? c : c + " mm";
      if (f.u === "%") return c.replace("%", "") + "%";
      return c + (f.u ? " " + (c === "1" && f.u === "layers" ? "layer" : f.u) : "");
    }).join(" / ");
  }
  function snow(f, sc) {
    var x = opar(sc), m = SB.map, ps = Object.keys(m).filter(function (p) { return !x.p || p.toLowerCase() === x.p; });
    var sp = function (t) { return '<span>' + esc(t) + '</span>'; };
    var a = ps.map(function (p) {
      var o = {};
      Object.keys(m[p]).forEach(function (z) { var v = (SB.vals[m[p][z]] || {})[f.k]; if (v != null && (!x.s || !z || z === x.s)) o[sval(f, v)] = 1; });
      return [p, Object.keys(o)];
    }).filter(function (y) { return y[1].length; });
    if (!a.length) return "";
    if (a.every(function (y) { return y[1].length === 1 && y[1][0] === a[0][1][0]; })) return sp(a[0][1][0]);
    if (a.some(function (y) { return y[1].length > 1; })) return sp("Varies by nozzle size");
    return a.length > 2 ? sp("Varies by printer") : a.map(function (y) { return esc(y[0]) + " " + sp(y[1][0]); }).join(", ");
  }
  var oval = function (k, v) { var f = sdef(k); return f && v !== "" ? sval(f, v) : oshow(v); };
  function sask() {
    var q = [S.material, S.vendor, S.name].join("|");
    if (SB.q === q) return;
    SB = { q: q, vals: {}, map: {}, pvals: {}, pmap: {}, proc: {} };
    orca.postMessage({ type: "os_base", q: q, fil: { material: S.material, vendor: { name: S.vendor }, name: S.name } });
  }
  // G-code starts from the base preset's own, since a saved one replaces it.
  function sraw(k) {
    var f = sdef(k), o = {};
    if (!f || f.t !== "text") return "";
    Object.keys(SB.vals).forEach(function (b) { if (SB.vals[b][k] != null) o[SB.vals[b][k]] = 1; });
    return Object.keys(o).length === 1 ? Object.keys(o)[0] : "";
  }
  var shas = function (f) { var b = Object.keys(SB.vals); return !b.length || b.some(function (n) { return SB.vals[n][f.k] != null; }); };
  function sctl(f, v, at) {
    if (f && f.t === "bool") return '<div class="seg osb">' + [["1", "On"], ["0", "Off"]].map(function (x) { return '<button ' + at + ' data-bv="' + x[0] + '" class="' + (scell(v).join() === x[0] ? "on" : "") + '">' + x[1] + '</button>'; }).join("") + '</div>';
    if (f && f.t === "enum") return '<div class="in"><select ' + at + '><option value="">Choose…</option>' + f.e.map(function (x) { return '<option value="' + esc(x) + '"' + (x === scell(v).join() ? " selected" : "") + '>' + esc(x.replace(/ Lift$/, "")) + '</option>'; }).join("") + '</select></div>';
    if (f && f.t === "text") return '<textarea ' + at + ' rows="4" spellcheck="false" class="code">' + esc(sdec(v) || "") + '</textarea>';
    var u = f && f.u;
    return '<div class="in"><input ' + at + ' value="' + esc(u === "%" ? v.replace(/%/g, "") : v) + '"' + (u ? ' style="padding-right:' + (18 + u.length * 7) + 'px"' : "") + '>' + (u ? '<span class="u">' + esc(u) + '</span>' : "") + '</div>';
  }
  var T = window.__spoolioT || function (x) { return x; };
  function pPick(o) {
    var f = sdef(onw.k), S0 = ((D && D.sets) || []).filter(function (x) { return x.p !== "Setting Overrides" && shas(x); }), q = onw.q.trim().toLowerCase(), h;
    h = '<button class="pkb' + (onw.o ? " op" : "") + '" data-a="pk"><span' + (f ? "" : ' class="ph"') + '>' + esc(f ? f.l : "Choose a setting…") + '</span><i></i></button>';
    if (onw.o) {
      var tabs = S0.reduce(function (a, x) { if (a.indexOf(x.p) < 0) a.push(x.p); return a; }, []), ws = q.split(/\s+/);
      var hit = S0.filter(function (x) { var t = [x.l, T(x.l), x.g, T(x.g), x.k].join(" ").toLowerCase(); return (q || !onw.t || x.p === onw.t) && ws.every(function (w) { return t.indexOf(w) >= 0; }); });
      var last = "", all = o["*"] || {};
      var moved = q && ((D && D.sets) || []).some(function (x) { var t = [x.l, T(x.l), x.g, T(x.g), x.k].join(" ").toLowerCase(); return x.p === "Setting Overrides" && shas(x) && ws.every(function (w) { return t.indexOf(w) >= 0; }); });
      var go = moved ? '<button class="pki" data-ov="ovr"><span>Setting Overrides</span><small>Retraction, z-hop, wipe and ironing have their own tab</small></button>' : "";
      return h + '<div class="pkp"><div class="in"><input data-on="q" placeholder="Search, e.g. fan or temperature" value="' + esc(onw.q) + '"></div>' +
        '<div class="pkt">' + [""].concat(tabs).map(function (t) { return '<button data-pt="' + esc(t) + '" class="' + (!q && onw.t === t || q && !t ? "on" : "") + '">' + esc(t || "All") + '</button>'; }).join("") + '</div>' +
        '<div class="pkl">' + (hit.map(function (x) {
          var g = x.p + x.g, hd = g !== last ? '<div class="pkg">' + (q || !onw.t ? '<span>' + esc(x.p) + '</span> · ' : "") + '<span>' + esc(x.g) + '</span></div>' : ""; last = g;
          return hd + '<button class="pki" data-pk="' + x.k + '"><span>' + esc(x.l) + '</span><small>' + (all[x.k] != null ? '<b>Saved</b> <span>' + esc(sval(x, all[x.k])) + '</span>' : snow(x, "*")) + '</small></button>';
        }).join("") + go || '<div class="pkn">No setting matches your search.</div>') + '</div></div>';
    }
    if (!f) return h;
    var now = snow(f, onw.sc);
    return h + '<div class="pkf' + (f.t === "text" ? " wide" : "") + '"><div><label class="fl">Use For</label><div class="in"><select data-on="sc">' + oscOpts().map(function (x) { return '<option value="' + esc(x[0]) + '"' + (onw.sc === x[0] ? " selected" : "") + '>' + esc(x[1]) + '</option>'; }).join("") + '</select></div></div>' +
      '<div><label class="fl">New Value</label>' + sctl(f, onw.v, 'data-on="v"') + '</div><button class="sb pri" data-a="os-add"' + (onw.v.trim() !== "" ? "" : " disabled") + '>Add</button></div>' +
      (now ? '<div class="pkc"><span>Base preset now:</span> <b>' + now + '</b></div>' : "");
  }
  function pRev() {
    var h = '<div class="pv">' + card() + '</div>';
    if (mode === "edit") {
      var d = diffs();
      if (!d.length) return h + '<div class="note">No changes yet.</div>';
      return h + '<dl class="kv">' + d.map(function (x) { return '<dt>' + esc(x.l) + (x.fil ? '<span class="fil">Filament</span>' : "") + '</dt><dd><span class="o">' + esc(x.o) + '</span> → <span class="nw">' + esc(x.n) + '</span></dd>'; }).join("") + '</dl>';
    }
    var newf = pick.indexOf("mine:") !== 0, c = D ? D.cur : "€";
    var rows = [["Filament", (S.name || "Not Chosen") + (newf && S.name ? " (New in Spoolman)" : ""), 0], ["Manufacturer", S.vendor || "-", 0], ["Remaining", g(S.remaining_weight) + " of " + g(S.initial_weight), 1],
      ["Empty Spool", g(S.spool_weight), 1], ["Location", S.location || "-", 2], ["Lot / Price", (S.lot_nr || "-") + " · " + (S.price !== "" ? S.price + " " + c : "-"), 2], ["RFID Tag", S.tag || "None", 3]];
    if (D && D.use_printers.length) rows.splice(6, 0, ["Use With", useTxt(S.use), 2]);
    if (ofs()) rows.push(["OrcaSlicer Settings", sum("os"), steps().map(function (x) { return x[0]; }).indexOf("os")]);
    return h + '<dl class="kv">' + rows.map(function (r) { return '<dt>' + r[0] + '</dt><dd>' + esc(r[1]) + '<a data-go="' + r[2] + '">Change</a></dd>'; }).join("") + '</dl>';
  }
  function draw() {
    var st = steps(), id = st[step][0], d = diffs(), n = d.length;
    var pages = { fil: pFil, amt: pAmt, sto: pSto, tag: pTag, os: pOs, rev: pRev };
    var lead = { fil: mode === "add" ? "Choose an existing filament or create a new filament." : "Shared by every spool of this filament.",
      amt: "How much is on the spool.", sto: "Where it's kept.", tag: "Tag and your Spoolman fields.", os: "Your calibrated values and other OrcaSlicer settings for this filament's presets.",
      rev: mode === "add" ? "Check, then add." : "Your changes." };
    var last = step === st.length - 1, nc = "Save " + n + (n === 1 ? " Change" : " Changes");
    var main = last ? (mode === "add" ? '<button class="sb pri" data-a="save"' + (S.name && !busy ? "" : " disabled") + '>' + (busy ? "Adding…" : "Add Spool to Spoolman") + '</button>'
        : '<button class="sb pri" data-a="save"' + (n && !busy ? "" : " disabled") + '>' + (busy ? "Saving…" : n ? nc : "Save Changes") + '</button>')
      : '<button class="sb pri" data-a="next"' + (ok(id) ? "" : " disabled") + '>Next: ' + st[step + 1][1] + ' ›</button>';
    var quick = mode === "edit" && !last && n ? '<button class="sb" data-a="save"' + (busy ? " disabled" : "") + '>' + (busy ? "Saving…" : nc) + '</button>' : "";
    var top = pc.querySelector(".body"), y = top ? top.scrollTop : 0, same0 = pc.dataset.at === mode + step;
    pc.classList.toggle("fresh", pc.hidden);
    pc.innerHTML = '<div class="card">' +
      '<div class="top"><h2>' + (mode === "add" ? "Add Spool" : esc(M.name || "Spool") + '<span>Spool #' + esc(cur) + '</span>') + '</h2><button class="x" data-a="close" title="Close">×</button></div>' +
      '<div class="mid"><nav class="rail">' + st.map(function (x, i) {
        var cls = (i === step ? " on" : "") + (mode === "edit" && chgStep(x[0]) ? " chg" : (i < step && ok(x[0]) ? " done" : ""));
        var lk = i > 0 && !ok("fil") ? " lock" : "";
        return '<button class="st' + cls + lk + '" data-go="' + i + '"' + (lk ? ' aria-disabled="true"' : "") + '><span class="n">' + (cls.indexOf("done") >= 0 ? "✓" : i + 1) + '</span><span><b>' + x[1] + '</b><small>' + esc(sum(x[0])) + '</small></span></button>';
      }).join("") +
      '<div class="mini"><span class="d" style="background:#' + (S.color_hex || "555555") + '"></span><span><b>' + esc(S.name || "New Spool") + '</b><span>' + g(S.remaining_weight) + (S.location ? " · " + esc(S.location) : "") + '</span></span></div></nav>' +
      '<div class="body"><h3><span class="emoji">' + st[step][2] + '</span>' + st[step][1] + '</h3><p class="lead">' + lead[id] + '</p>' +
      (err ? '<div class="note bad" style="margin:0 0 14px">' + esc(err) + '</div>' : "") + pages[id]() + '</div></div>' +
      '<div class="bot"><span class="pg">Step ' + (step + 1) + ' of ' + st.length + '<span class="dots">' + st.map(function (x, i) { return '<i class="' + (i === step ? "on" : "") + '"></i>'; }).join("") + '</span></span>' +
      (step ? '<button class="sb" data-a="back">‹ Back</button>' : '<button class="sb ghost" data-a="close">Cancel</button>') + quick + main + '</div>' +
      (ask ? '<div class="ask"><div class="box">' + ask + '</div></div>' : "") + '</div>';
    pc.dataset.at = mode + step;
    if (same0) pc.querySelector(".body").scrollTop = y;
    pc.hidden = false;
  }
  function num(x) { var n = parseFloat(String(x).replace(",", ".")); return isNaN(n) ? x : n; }
  var NUM = ["initial_weight", "spool_weight", "remaining_weight", "price", "diameter", "density", "ext", "bed", "dry_days"];
  function keep(fn) {
    var a = document.activeElement, sel = null, pos = a && a.selectionStart, raw = a && a.value;
    if (a && a.dataset) { if (a.dataset.k) sel = '[data-k="' + a.dataset.k + '"]'; else if (a.dataset.x) sel = '[data-x="' + a.dataset.x + '"]'; else if (a.dataset.q) sel = '[data-q="1"]'; else if (a.dataset.m) sel = 'input[data-m="' + CSS.escape(a.dataset.m) + '"]'; else if (a.dataset.o) sel = ':is(input,textarea)[data-o="' + CSS.escape(a.dataset.o) + '"]'; else if (a.dataset.on) sel = ':is(input,textarea' + (a.dataset.on === "ovs" ? ",select" : "") + ')[data-on="' + a.dataset.on + '"]'; else if (a.dataset.k2) sel = '[data-k2="' + a.dataset.k2 + '"]'; }
    fn(); draw();
    if (sel) {
      var b = pc.querySelector(sel);
      if (b) {
        if (typeof raw === "string" && b.value !== raw && /^\s*-?\d*[.,]?\d*\s*$/.test(raw) && num(raw) === num(b.value)) b.value = raw;
        b.focus(); try { b.setSelectionRange(pos, pos); } catch (e) {}
      }
    }
  }
  var INT = ["ext", "bed", "dry_days"];
  pc.addEventListener("click", function (e) {
    var b = e.target.closest("button"), d = b && b.dataset; if (!d) return;
    if (d.ov) { osv = d.ov; draw(); }
    if (d.pt != null) { onw.t = d.pt; onw.q = ""; draw(); }
    if (d.pk) { onw.k = d.pk; onw.v = sraw(d.pk); onw.o = false; draw(); }
    if (d.bv) { if (d.on) onw.v = d.bv; else if (d.o) oput(d.o, d.bv); draw(); }
  });
  function oput(at, v) { var i = at.indexOf("|"), o = S[ow()] = S[ow()] || {}, sc = at.slice(0, i); (o[sc] = o[sc] || {})[at.slice(i + 1)] = v; }
  function nf(d) {
    var sk = d.on === "v" ? onw.k : d.o ? d.o.slice(d.o.indexOf("|") + 1) : "", sf = sk && sdef(sk);
    if (sf) return d.list ? "l" : sf.t === "int" ? "i" : sf.t === "num" || sf.t === "pct" ? (/restart_extra/.test(sk) ? "-d" : "d") : "";
    if (d.k === "usedg") return "-d";
    if (d.k) return d.k === "mw" || NUM.indexOf(d.k) >= 0 ? (INT.indexOf(d.k) >= 0 ? "i" : "d") : "";
    if (d.m) return "d";
    if (d.x) { var f = fields().filter(function (x) { return x.key === d.x; })[0]; if (!f) return ""; return f.type === "integer" ? "-i" : f.type === "float" ? "-d" : /range/.test(f.type) ? "r" : ""; }
    return "";
  }
  function nclean(v, k) {
    if (k === "r") return v.replace(/,/g, ".").replace(/[^0-9. \-]/g, "");
    if (k === "l") return v.replace(/[^0-9.,%\-nil ]/g, "");
    var neg = k.charAt(0) === "-" && /^\s*-/.test(v), i = k.slice(-1) === "i";
    v = v.replace(i ? /[^0-9]/g : /[^0-9.,]/g, "").replace(/,/g, ".");
    var j = v.indexOf(".");
    if (j >= 0) v = v.slice(0, j + 1) + v.slice(j + 1).replace(/\./g, "");
    return (neg ? "-" : "") + v;
  }
  function nfix(t) {
    var k = nf(t.dataset); if (!k) return;
    var v = t.value, c = nclean(v, k); if (c === v) return;
    var p = t.selectionStart == null ? c.length : nclean(v.slice(0, t.selectionStart), k).length;
    t.value = c; try { t.setSelectionRange(p, p); } catch (e) {}
  }
  pc.addEventListener("input", function (e) {
    var t = e.target, d = t.dataset;
    if (t.tagName === "SELECT") return;
    nfix(t);
    keep(function () {
      if (d.k === "usedg") { cu = t.value; var c = parseFloat(cu) || 0, b = M ? Number(M.remaining_weight) || 0 : Number(S.initial_weight) || 0; S.remaining_weight = r2(Math.max(0, b - c)); }
      else if (d.k === "mw") { mw = t.value.trim() === "" ? null : num(t.value); fromMw(); }
      else if (d.k) {
        S[d.k] = NUM.indexOf(d.k) >= 0 && t.value !== "" ? num(t.value) : (d.k === "color_hex" ? t.value.replace("#", "").toUpperCase() : t.value);
        if (d.k === "initial_weight" && mode === "add" && !used) S.remaining_weight = S.initial_weight;
        if (used === "mw" && (d.k === "spool_weight" || d.k === "initial_weight")) fromMw();
        if (used === "use" && !M && d.k === "initial_weight") S.remaining_weight = r2(Math.max(0, (Number(S.initial_weight) || 0) - (parseFloat(cu) || 0)));
        if (mode === "add" && FILK.indexOf(d.k) >= 0 && src === "new") { pick = "new"; S.fid = null; S.ext_id = ""; }
      }
      if (d.m) { var mi = d.m.indexOf("|"); mset(S[ow()] = S[ow()] || {}, mx.p, d.m.slice(0, mi), d.m.slice(mi + 1), TX[mx.k], t.value.trim()); }
      if (d.x) { var f = fields().filter(function (x) { return x.key === d.x; })[0]; if (f) S.extra[d.x] = xval(f, t.value); }
      if (d.o) oput(d.o, sput(d.o.slice(d.o.indexOf("|") + 1), t.value));
      if (d.on) onw[d.on] = d.on === "v" ? sput(onw.k, t.value) : t.value;
      if (d.q) { q = t.value; if (src === "cat") { clearTimeout(ct); ct = setTimeout(function () { ct = null; find(q); keep(function () {}); }, 350); } }
    });
  });
  pc.addEventListener("change", function (e) { var d = e.target.dataset; if (d.x && e.target.tagName === "SELECT") { S.extra[d.x] = e.target.value; draw(); } if (d.on === "ovs") { keep(function () { ovs = e.target.value; }); } else if (d.on === "sc") { onw.sc = e.target.value; draw(); } else if (d.on === "v" && e.target.tagName === "SELECT") { onw.v = e.target.value; draw(); } else if (d.o && e.target.tagName === "SELECT") { oput(d.o, e.target.value); draw(); } });
  function done() { pc.hidden = true; pc.innerHTML = ""; ask = ""; cur = null; mode = null; }
  function close() {
    if (busy) return;
    var n = diffs().length, dirty = mode === "edit" ? n : (S.name || S.location || S.tag);
    if (!dirty) return done();
    ask = '<h4>' + (mode === "edit" ? "Discard " + n + (n === 1 ? " Change" : " Changes") + "?" : "Discard This Spool?") + '</h4><p>' + (mode === "edit" ? "Your edits to " + esc(M.name) + " haven't been saved to Spoolman." : "The spool hasn't been added to Spoolman yet.") +
      '</p><div class="row"><button class="sb" data-a="stay">Keep Editing</button><button class="sb amb" data-a="drop">Discard</button></div>'; draw();
  }
  // An emptied cell takes the printer's value, so the other nozzles keep their places. A half typed comma goes.
  function tidy(w, m) {
    var cells = function (v) { return String(v || "").split(",").map(function (x) { return x.trim(); }); };
    Object.keys(m || {}).forEach(function (sc) {
      Object.keys(m[sc]).forEach(function (k) {
        if (!isov(k) || m[sc][k].indexOf(",") < 0) return;
        var a = cells(m[sc][k]), n = Math.max(cells(((M && M[w] && M[w][sc]) || {})[k]).length, cells(ovnow(w, m, sdef(k), sc).v).length);
        while (a.length > n && a[a.length - 1] === "") a.pop();
        m[sc][k] = a.join("") ? a.map(function (x) { return x || "nil"; }).join(",") : "";
      });
    });
  }
  function save() {
    if (busy) return;
    var msg = { type: "spool_save", id: mode === "edit" ? cur : null, fid: S.fid, spool: {}, fil: {}, extra: {} };
    if (mode === "edit") {
      diffs().forEach(function (x) {
        if (SPK.indexOf(x.k) >= 0) msg.spool[x.k] = S[x.k];
        else if (FILK.indexOf(x.k) >= 0) msg.fil[x.k] = S[x.k];
        else if (x.k === "tag") msg.extra.tag = S.tag.trim();
        else if (x.k === "use") msg.use = S.use;
        else if (x.k === "dried") (msg.dry = msg.dry || {}).at = S.dried;
        else if (x.k === "dry_days") (msg.dry = msg.dry || {}).days = S.dry_days;
        else if (x.k.indexOf("o:") === 0) return;
        else msg.extra[x.k.slice(2)] = S.extra[x.k.slice(2)];
      });
    } else {
      if (pick.indexOf("mine:") !== 0) {
        msg.fid = null;
        FILK.forEach(function (k) { msg.fil[k] = S[k]; });
        msg.fil.weight = S.initial_weight; msg.fil.spool_weight = S.spool_weight;
        if (S.ext_id) msg.fil.external_id = S.ext_id;
      }
      SPK.forEach(function (k) { msg.spool[k] = k === "remaining_weight" && !used ? S.initial_weight : S[k]; });
      fields().forEach(function (f) { var v = S.extra[f.key]; if (v !== "" && v !== false && v != null) msg.extra[f.key] = v; });
      if (S.tag.trim()) msg.extra.tag = S.tag.trim();
      if (S.use && S.use.length) msg.use = S.use;
      if (S.dried) (msg.dry = msg.dry || {}).at = S.dried;
      if (!same(S.dry_days, S.dd0)) (msg.dry = msg.dry || {}).days = S.dry_days;
    }
    if (ofs()) {
      var b0 = M || { of: S.of0 || {}, os: {} };
      tidy("of", S.of); tidy("os", S.os);
      if (JSON.stringify(S.of) !== JSON.stringify(b0.of)) (msg.os = msg.os || {}).fil = S.of;
      if (perSp() && JSON.stringify(S.os) !== JSON.stringify(b0.os || {})) (msg.os = msg.os || {}).spool = S.os;
    }
    busy = true; err = ""; draw();
    orca.postMessage(msg);
  }
  var fsI = null, fsP = {};
  function fsDraw() {
    var it = fsI.items, x0 = it[0], cl = it.filter(function (x) { return x.clash; }), ok = it.filter(function (x) { return !x.clash; });
    var seg = function (id, opts) { return '<span class="fsg">' + opts.map(function (o) { return '<button type="button" data-fs="' + esc(id) + '" data-v="' + o[0] + '" class="' + (fsP[id] === o[0] ? "on" : "") + '">' + esc(o[1]) + '</button>'; }).join("") + '</span>'; };
    var sc = function (x) { return seg(x.id, (x.nscope ? [["nozzle", x.nscope + " Only"]] : []).concat([["printer", x.printer + " Only"], ["all", "All Printers"]])); };
    pc.innerHTML = '<div class="dcard fs"><div class="dh"><span class="pulse"></span>' + (ok.length ? "Save OrcaSlicer Changes to Spoolman?" : "Changed in Both Places") + '</div>' +
      '<p style="margin-top:0">' + (ok.length ? "You changed a Spoolio preset in OrcaSlicer. Save the changes to Spoolman so they come back at the next Spoolio sync." : "These settings changed in OrcaSlicer and in Spoolman since the last sync. Pick the value to keep.") + '</p>' +
      '<div class="fsh"><span class="d" style="background:#' + esc(x0.c || "555555") + '"></span><b>' + esc(x0.preset) + '</b></div>' +
      (ok.length ? '<div class="fst"><table><tr><th>Setting</th><th>Change</th><th>Use For</th></tr>' + ok.map(function (x) {
        return '<tr><td>' + esc(x.label) + '<code>' + esc(x.k) + '</code>' + (x.own && fsP[x.id] === "all" ? '<small class="fso">Saves to your own Spoolman field</small>' : "") + '</td><td class="v"><s>' + esc(x.oshow || "-") + '</s><span class="ar">&rarr;</span><b>' + esc(x.nshow) + '</b></td><td>' + sc(x) + '</td></tr>';
      }).join("") + '</table></div>' : "") +
      cl.map(function (x) {
        return '<div class="fcf"><div class="h">' + esc(x.label) + '</div><div style="color:var(--orca-muted);font-size:12px">It\'s <b>' + esc(x.nshow) + '</b> in OrcaSlicer and <b>' + esc(x.smshow) + '</b> in Spoolman.' +
          (fsP[x.id] === "skip" ? " Discard your edit in OrcaSlicer to use the Spoolman value." : "") + '</div>' +
          seg(x.id, [[fsI.scope === "all" ? "all" : "printer", "Keep " + x.nshow + " (OrcaSlicer)"], ["skip", "Keep " + x.smshow + " (Spoolman)"]]) + '</div>';
      }).join("") +
      (ok.length ? '<p>Once saved, OrcaSlicer stops showing the preset as modified. Not Now keeps your edits in OrcaSlicer only.</p>' : '<p></p>') +
      '<div class="row"><button class="sb ghost" data-a="fs-never">Never for This Preset</button><span class="grow"></span><button class="sb ghost" data-a="fs-later">Not Now</button><button class="sb pri" data-a="fs-save">' + (ok.length ? "Save to Spoolman" : "Keep These") + '</button></div></div>';
  }
  function fsPrompt(m) {
    if (!m.items || !m.items.length) return;
    fsI = m; fsP = {};
    m.items.forEach(function (x) { fsP[x.id] = m.scope === "all" ? "all" : "printer"; });
    pc.tune = null; pc.det = null; pc.fs = true; mode = null; pc.dataset.at = ""; fsDraw(); pc.hidden = false;
  }
  function tunePrompt(items) {
    items = (items || []).filter(function (x) { return !tseen[x.id]; });
    if (!items.length) return;
    items.forEach(function (x) { tseen[x.id] = 1; });
    pc.innerHTML = '<div class="dcard"><div class="dh"><span class="pulse"></span>New Tuning Values</div><div class="tls">' +
      items.map(function (x) {
        return '<div class="dsp"><span class="d" style="background:#' + (x.c || "555555") + '"></span><span><b>' + esc(x.name) + '</b><small>' + esc(x.label) + ': ' +
          esc(x.old == null ? "Not Set" : x.old) + ' → <b>' + esc(x.new) + '</b> · ' + esc((x.src === "slice" ? "From your slice on " : "Calibrated on ") + x.printer) + '</small></span></div>';
      }).join("") + '</div><p>Save ' + (items.length === 1 ? "this" : "these") + ' to Spoolman so your presets keep ' + (items.length === 1 ? "it" : "them") + '?</p>' +
      '<div class="row"><button class="sb ghost" data-a="tune-skip">Not Now</button><button class="sb pri" data-a="tune-save">Update Spoolman</button></div></div>';
    pc.tune = items.map(function (x) { return x.id; }); pc.det = null; mode = null; pc.dataset.at = ""; pc.hidden = false;
  }
  function saved(r) {
    if (!busy) return;
    busy = false;
    if (!r.ok) { err = r.error || "Spoolman didn't accept it."; draw(); return; }
    var n = diffs().length, nm = S.name;
    done();
    if (r.added) toast('<b>✓</b> Added spool #' + esc(r.id) + ', ' + esc(nm) + ', to Spoolman' + (r.made ? " (new filament created)" : "") + '.');
    else toast('<b>✓</b> Saved ' + n + (n === 1 ? " change" : " changes") + ' to Spoolman.');
  }
  function prefill(n) {
    ams = n; used = n.pct != null && n.pct < 100 ? "use" : false;
    S.name = n.name; S.vendor = "Bambu Lab"; S.material = n.m; S.color_hex = n.c; S.diameter = n.dia; S.ext = nv(n.e); S.bed = nv(n.b);
    S.initial_weight = n.w; S.spool_weight = 250; S.remaining_weight = n.pct == null ? n.w : Math.round(n.w * n.pct / 100);
    if (used) cu = String(r2(n.w - S.remaining_weight));
    S.tag = n.uid; S.location = n.printer + (n.unit ? " " + n.unit : "");
    var mine = fils().filter(function (f) { return /bambu/i.test(f.v) && f.m === n.m && f.c === n.c; })[0];
    if (mine) { src = "mine"; fromFil(mine, "mine"); }
    else { src = "cat"; q = "Bambu " + n.name; auto = n.c; pick = "new"; find(q); }
  }
  function det(n) {
    seen[n.uid] = 1;
    pc.innerHTML = '<div class="dcard"><div class="dh"><span class="pulse"></span>New Spool Detected</div>' +
      '<div class="dsp"><span class="d" style="background:#' + (n.c || "555555") + '"></span><span><b>Bambu Lab ' + esc(n.name) + '</b><small>' + esc(n.printer + " · " + n.where + " · " + n.m) + (n.pct != null ? " · " + n.pct + "% Left" : "") + '</small></span></div>' +
      '<p>Not in Spoolman yet. Add it?</p>' +
      '<div class="dtag"><span>RFID Tag</span><code>' + esc(n.uid) + '</code></div>' +
      '<div class="row"><button class="sb ghost" data-a="det-later">Not Now</button><button class="sb pri" data-a="det-add">Add to Spoolman</button></div></div>';
    pc.det = n; mode = null; pc.dataset.at = ""; pc.hidden = false;
  }
  pc.addEventListener("click", function (e) {
    if (e.target === pc) { if (!mode) { pc.hidden = true; return; } return close(); }
    var t = e.target.closest("[data-a],[data-go],[data-src],[data-pick],[data-used],[data-xb],[data-use],[data-mk],[data-mp],[data-me],[data-og],[data-fs]"); if (!t) return;
    var d = t.dataset;
    if (d.go != null) { if (+d.go > 0 && !ok("fil")) return; step = +d.go; ask = ""; draw(); pc.querySelector(".body").scrollTop = 0; return; }
    if (d.src) { src = d.src; q = ""; draw(); return; }
    if (d.pick != null) { var r = pFil.rows[+d.pick]; if (r) { fromFil(r.f, src); draw(); } return; }
    if (d.used != null) {
      used = d.used === "true" ? true : d.used === "false" ? false : d.used; mw = null; cu = "";
      if (M) S.remaining_weight = M.remaining_weight; else if (!used || used === "use") S.remaining_weight = S.initial_weight;
      draw(); return;
    }
    if (d.xb) { S.extra[d.xb] = !S.extra[d.xb]; draw(); return; }
    if (d.mk) { mx.k = d.mk; draw(); return; }
    if (d.me != null) { mx.e = d.me; draw(); return; }
    if (d.mp) { mx.p = d.mp; draw(); return; }
    if (d.og) { og = d.og; draw(); return; }
    if (d.fs) { fsP[d.fs] = d.v; fsDraw(); return; }
    if (d.use != null) {
      var u = (S.use || []).slice(), i = u.indexOf(d.use);
      if (!d.use) u = []; else if (i >= 0) u.splice(i, 1); else u.push(d.use);
      S.use = u; draw(); return;
    }
    var a = d.a;
    if (a === "next") { step++; draw(); pc.querySelector(".body").scrollTop = 0; }
    if (a === "back") { step--; draw(); }
    if (a === "close") close();
    if (a === "stay") { ask = ""; draw(); }
    if (a === "drop") done();
    if (a === "save") save();
    if (a === "unlock") { unlock = true; draw(); }
    if (a === "dried-now") { var dn = new Date(); S.dried = dn.getFullYear() + "-" + ("0" + (dn.getMonth() + 1)).slice(-2) + "-" + ("0" + dn.getDate()).slice(-2); draw(); }
    if (a === "dried-clear") { S.dried = ""; draw(); }
    if (a === "det-later") { orca.postMessage({ type: "new_skip", uid: pc.det.uid }); pc.hidden = true; toast("Won't ask again for this spool."); }
    if (a === "det-add") { var n = pc.det; openAdd(); prefill(n); draw(); }
    if (a === "pk") { onw.o = !onw.o; onw.q = ""; draw(); if (onw.o) pc.querySelector('[data-on="q"]').focus(); return; }
    if (a === "os-rm") { var ri = d.o.indexOf("|"), rs = d.o.slice(0, ri), rm = S[ow()][rs]; if (rm) { delete rm[d.o.slice(ri + 1)]; if (!Object.keys(rm).length) delete S[ow()][rs]; } draw(); return; }
    if (a === "os-add") {
      var nk = onw.k.trim(), nv2 = onw.v.trim();
      if (!/^[a-z0-9_]+$/.test(nk) || nv2 === "") return;
      (S[ow()][onw.sc] = S[ow()][onw.sc] || {})[nk] = nv2; onw.k = ""; onw.v = ""; onw.sc = "*"; draw(); return;
    }
    if (a === "ov-tick" || a === "ov-rm") { ovclick(a, d.k2); keep(function () {}); return; }
    if (a === "tune-orca") { tmsg = "Reading OrcaSlicer…"; draw(); orca.postMessage({ type: "tune_orca" }); }
    if (a === "fs-save" || a === "fs-never") { orca.postMessage({ type: "fs_apply", pick: fsP, never: a === "fs-never" }); pc.hidden = true; pc.innerHTML = ""; pc.fs = null; if (a === "fs-save") toast("Saving to Spoolman…"); }
    if (a === "fs-later") { pc.hidden = true; pc.innerHTML = ""; pc.fs = null; }
    if (a === "tune-skip" || a === "tune-save") { orca.postMessage({ type: "tune_apply", ids: pc.tune, save: a === "tune-save" }); pc.hidden = true; pc.innerHTML = ""; }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || pc.hidden) return;
    if (!mode) pc.hidden = true; else if (ask) { ask = ""; draw(); } else close();
  });
  orca.onMessage(function (m) {
    if (!m) return;
    if (m.type === "spools" && m.ok) {
      spools = m.spools || [];
      if (m.can_edit && !canEdit && !D) load();
      canEdit = m.can_edit === true;
    } else if (m.type === "editor") {
      if (m.ok) D = m;
      if (D && S && (S.use == null || (mode === "edit" && M && same(S.use, M.use)))) { S.use = mode === "edit" ? (D.use[cur] || []).slice() : []; if (M) M.use = S.use.slice(); }
      if (mode) keep(fillX);
    } else if (m.type === "os_base") {
      if (m.q !== SB.q) return;
      SB.vals = m.vals || {}; SB.map = m.map || {}; SB.pvals = m.pvals || {}; SB.pmap = m.pmap || {}; SB.proc = m.proc || {};
      if (mode) keep(function () {});
    } else if (m.type === "catalogue") {
      if (m.q !== cat.q) return;
      cat.busy = false; cat.items = m.items || []; cat.more = !!m.more; cat.err = m.ok ? "" : m.error;
      if (auto && mode === "add") {
        var hit = cat.items.filter(function (f) { return /bambu/i.test(f.v) && f.c === auto; })[0];
        auto = null;
        if (hit) fromFil(hit, "cat"); else src = "new";
      }
      if (mode === "add") keep(function () {});
    } else if (m.type === "spool_saved") {
      saved(m);
    } else if (m.type === "live" && pc.hidden && !document.getElementById("view-main").classList.contains("view-hidden")) {
      var n = canEdit && Array.isArray(m["new"]) ? m["new"].filter(function (x) { return !seen[x.uid]; })[0] : null;
      if (n) det(n); else if (Array.isArray(m.tune)) tunePrompt(m.tune);
    } else if (m.type === "ps_poke") {
      orca.postMessage({ type: "psnap" });
    } else if (m.type === "fs_poke") {
      orca.postMessage({ type: "fs_scan", from: "slice" });
    } else if (m.type === "fs" && pc.hidden) {
      fsPrompt(m);
    } else if (m.type === "fs_done") {
      if (!m.ok) toast("Couldn't update Spoolman: " + esc(m.error || ""));
      else if (m.never) toast("Don't ask again for this preset.");
      else if (m.n) toast('<b>✓</b> Saved ' + plural(m.n, "setting") + ' to Spoolman' + (m.auto ? " from OrcaSlicer" : "") + '.');
    } else if (m.type === "tune_orca" && mode) {
      if (!m.ok) tmsg = m.error || "Couldn't read OrcaSlicer.";
      else {
        var o = S[ow()] = S[ow()] || {}, cols = mcols(mx.p), sz = m.size && mrows(mx.p).indexOf(m.size) >= 0 ? m.size : "";
        TKS().forEach(function (t) {
          var v = m.vals[t.k], nzm = (m.nz || {})[t.k] || {}, hit = Object.keys(nzm).filter(function (n) { var x = tpart(n); return (!x[0] || mboth(mx.p)) && (!x[1] || cols.indexOf(x[1]) >= 0); });
          if (v == null) return;
          if (m.both && mboth(mx.p)) Object.keys(o).forEach(function (sc) { var x = opar(sc); if (x.t && x.s === sz && x.p === (mx.p === "*" ? "" : mx.p.toLowerCase())) mset(o, mx.p, sz, x.t, t.key, ""); });
          if (hit.length) hit.forEach(function (n) { mset(o, mx.p, sz, n, t.key, String(nzm[n])); });
          else mset(o, mx.p, sz, "", t.key, String(v));
        });
        tmsg = "Filled in from " + m.preset + (sz ? ", into the " + sz + "mm row" : "") + (mx.p !== "*" ? " for " + mx.p : "") + ". Check them, then save.";
      }
      if (steps()[step] && steps()[step][0] === "os") draw();
    } else if (m.type === "tune_done") {
      if (!m.ok) toast("Couldn't update Spoolman: " + esc(m.error || ""));
      else if (m.left) toast('<b>✓</b> Saved ' + plural(m.n || 0, "value") + ' to Spoolman. Left unchanged, as Spoolio can\'t read them: <span translate="no">' + esc(m.left) + '</span>.');
      else toast(m.save ? '<b>✓</b> Saved ' + plural(m.n || 0, "value") + ' to Spoolman.' : "Won't ask again for these values.");
    }
  });
