
  var $ = function (id) { return document.getElementById(id); };
  var card = $("pm-card"), I = null, C = null, t = 0, PN = "{name} @ {printer}";
  if (!card) return;
  function radio(n) { var x = document.querySelector('input[name="' + n + '"]:checked'); return x ? x.value : ""; }
  function setRadio(n, v) { var x = document.querySelector('input[name="' + n + '"][value="' + v + '"]'); if (x) x.checked = true; }
  function sq(c) { return '<span class="pm-sq" style="background:' + esc(c || "transparent") + '"></span>'; }
  function cur() {
    var pr = {}, bs = Object.assign({}, C ? C.bases : {});
    document.querySelectorAll("#pm-prs [data-p]").forEach(function (r) { pr[r.dataset.p] = { on: r.querySelector("input").checked, group: r.querySelector("select").value }; });
    document.querySelectorAll("#pm-mats select").forEach(function (s) { if (s.value) bs[s.dataset.m] = s.value; else delete bs[s.dataset.m]; });
    var tk = {};
    document.querySelectorAll("#pm-card [data-take]").forEach(function (x) { tk[x.dataset.take] = x.checked; });
    return { on: $("pm-on").checked, per: radio("pm-per") || "filament", name: $("pm-name").value.trim() || PN, base: radio("pm-base") || "auto", sfx: $("pm-sfx").checked, printers: pr, bases: bs,
      take: tk, extra_map: $("pm-extra").checked, tune: C ? C.tune : {},
      sync: { on: $("pm-fs").checked, auto: radio("pm-fsa") === "auto", scope: radio("pm-fss") || "printer", clash: radio("pm-fsc") || "ask" } };
  }
  function spoolman() { var x = document.querySelector('input[name="spool-source"]:checked'); return !x || x.value === "spoolman"; }
  function look() {
    document.querySelectorAll("#pm-card .seg input").forEach(function (r) { r.parentNode.classList.toggle("on", r.checked); });
    var na = !I || !I.api || !spoolman();
    card.classList.toggle("pm-na", na);
    card.classList.toggle("pm-off", !$("pm-on").checked);
    card.classList.toggle("pm-fsoff", !$("pm-fs").checked);
    $("pm-wt").textContent = I && !I.api ? "This version of OrcaSlicer can't add presets." : !spoolman() ? "Only available with Spoolman as your spool source." : "";
    $("pm-warn").hidden = !$("pm-wt").textContent;
    $("pm-skt").textContent = !na && $("pm-on").checked && I ? (I.skip_msg || "") : "";
    $("pm-skip").hidden = !$("pm-skt").textContent;
    nm();
    sums();
  }
  function nm() {
    var p = ($("pm-name").value || PN).toLowerCase(), on = [];
    document.querySelectorAll("#pm-chips [data-tok]").forEach(function (b) { b.classList.toggle("used", p.indexOf("{" + b.dataset.tok + "}") >= 0); });
    document.querySelectorAll("#pm-prs [data-p]").forEach(function (r) { if (r.querySelector("input").checked && r.querySelector("select").value) on.push(r.querySelector(".check-row").textContent.trim()); });
    var w = on.length > 1 && p.indexOf("{printer}") < 0;
    $("pm-nmw").querySelector("span").textContent = w ? lst(on) + (on.length > 2 ? " all" : " both") + " get presets, so Spoolio adds @ Printer to the end to keep each name different." : "";
    $("pm-nmw").hidden = !w;
    var mx = (I && I.miss) || [];
    $("pm-nmx").querySelector("span").textContent = mx.length ? "None of your spools has a Spoolman extra field called " + lst(mx.map(function (k) { return "{" + k + "}"; })) + ", so " + (mx.length > 1 ? "those parts are" : "that part is") + " left out." : "";
    $("pm-nmx").hidden = !mx.length;
    var s = I && I.sample;
    $("pm-ex").hidden = !s;
    if (s) $("pm-ex").querySelector("b").textContent = s.name;
  }
  var OPEN = [];
  try { OPEN = JSON.parse(localStorage.getItem("spoolio.pmopen") || "[]") || []; } catch (e) { OPEN = []; }
  function lst(a) { return a.length > 1 ? a.slice(0, -1).join(", ") + " and " + a[a.length - 1] : a.join(""); }
  function sums() {
    var c = cur(), pr = [];
    document.querySelectorAll("#pm-prs [data-p]").forEach(function (r) { if (r.querySelector("input").checked) pr.push(r.querySelector(".check-row").textContent.trim()); });
    $("pm-s-pr").textContent = (c.per === "spool" ? "One per spool" : "One per filament") + " · " + (pr.length ? pr.join(", ") : "no printers ticked");
    $("pm-s-base").textContent = (c.base === "pick" ? "Chosen per material" : "Printer's own preset for each material") + (c.sfx ? " · suffixes ignored" : "");
    var tk = [["colour", "colour"], ["temps", "temperatures"], ["dens", "density"], ["cost", "cost"]].filter(function (x) { return c.take[x[0]]; }).map(function (x) { return x[1]; });
    var sm = tk.length ? lst(tk) : "nothing";
    $("pm-s-sm").textContent = sm.charAt(0).toUpperCase() + sm.slice(1) + (c.extra_map ? " · extra fields" : "");
    $("pm-s-sy").textContent = !c.sync.on ? "Off" : [c.sync.auto ? "Save automatically" : "Ask after each slice", c.sync.scope === "all" ? "all printers" : "this printer only",
      { ask: "ask on conflicts", spoolman: "Spoolman priority", orca: "OrcaSlicer priority" }[c.sync.clash]].join(" · ");
    var fl = (I && I.fs) || [], has = fl.filter(function (x) { return x.rows.length; }), fn = has.reduce(function (a, x) { return a + x.rows.length; }, 0);
    var bad = fl.some(function (x) { return x.bad; });
    $("pm-fsn").innerHTML = (bad ? '<b>Some settings in Spoolman can\'t be read.</b> ' + (fn ? '<br>' : '<a data-rv="open">Review Settings</a>') : "") + (fn ? fn + " setting" + (fn === 1 ? "" : "s") + " stored for " + has.length + (has.length === 1 ? (has[0].ent === "spool" ? " spool" : " filament") : (has[0].ent === "spool" ? " spools" : " filaments")) + '. <a data-rv="open">Review Settings</a>' : bad ? "" : "Nothing stored in Spoolman.");
    document.querySelectorAll("#pm-card .pm-sec").forEach(function (x) {
      var o = OPEN.indexOf(x.dataset.s) >= 0 && !(x.dataset.s === "sy" && !c.sync.on);
      x.classList.toggle("open", o); x.querySelector(".pm-sh").setAttribute("aria-expanded", o ? "true" : "false");
    });
    card.classList.toggle("pm-vals", OPEN.some(function (k) { return k === "sm" || (k === "sy" && c.sync.on); }));
  }
  function fold(sec) {
    var k = sec.dataset.s, i = OPEN.indexOf(k);
    if (k === "sy" && !$("pm-fs").checked) return;
    if (i >= 0) OPEN.splice(i, 1); else OPEN.push(k);
    try { localStorage.setItem("spoolio.pmopen", JSON.stringify(OPEN)); } catch (e) {}
    sums();
  }
  function ask() { clearTimeout(t); t = setTimeout(function () { orca.postMessage({ type: "presets_info", cfg: cur() }); }, 150); }
  function nz(names) {
    var s = (names || []).map(function (n) { var m = /(\d+(?:\.\d+)?)\s*(?:mm\s*)?nozzle/i.exec(n); return m ? m[1] : ""; }).filter(Boolean);
    return s.length ? "Nozzles: " + s.join(", ") + " mm" : (names || []).length ? names.length + " printer preset" + (names.length > 1 ? "s" : "") : "";
  }
  function status(d) {
    var el = $("pm-sync"), st = d.status || {}, txt;
    el.classList.remove("bad", "idle");
    if (st.err) { el.classList.add("bad"); txt = st.err; }
    else if (st.time) txt = st.n + " preset" + (st.n === 1 ? "" : "s") + " up to date, synced at " + st.time;
    else { el.classList.add("idle"); txt = "Not synced yet. Save to create your presets."; }
    $("pm-st").textContent = txt;
  }
  function prev(d) {
    var s = d.sample, h;
    if (!d.api) h = '<div class="pm-note">This version of OrcaSlicer can\'t add presets.</div>';
    else if (!s) h = '<div class="pm-note">' + (d.printers.some(function (p) { return p.on && p.group; }) ? "Your presets show here once Spoolio has loaded your spools." : "Tick a printer to see the presets Spoolio will add.") + '</div>';
    else {
      h = '<div class="label">Your Spool</div><div id="pm-real">' + (window.__spoolioCard ? window.__spoolioCard(s.spool) : "") + '</div>' +
        '<div class="pm-pv-dd"><div class="label pm-l">In OrcaSlicer, With ' + esc(s.printer) + ' Selected</div>' +
        '<div class="pm-dd"><div class="pm-dd-top">' + sq(s.colour) + esc(s.name) + '<span class="pm-car">▾</span></div><div class="pm-dd-list"><div class="pm-grp">Spoolio</div>' +
        s.list.map(function (x) { return '<div class="pm-it' + (x.n === s.name ? " sel" : "") + '">' + sq(x.c) + esc(x.n) + '</div>'; }).join("") +
        (s.more ? '<div class="pm-it dim">+ ' + s.more + ' more</div>' : "") +
        '<div class="pm-grp">System</div><div class="pm-it dim">' + sq("#888") + esc(s.base) + '</div></div></div></div>' +
        '<div class="pm-pv-tb"><div class="label pm-l">Copied From Spoolman</div><table class="pm-tb">' +
        s.rows.map(function (r) { return '<tr><td>' + esc(r[0]) + '</td><td>' + (r[0] === "Colour" && r[1].charAt(0) === "#" ? sq(r[1]) : "") + esc(r[1]) + '</td></tr>'; }).join("") + '</table>' +
        '<div class="label pm-l">Where Values Come From</div><div class="hint" style="margin-top:0">When two give the same setting, the higher one is used.</div><ol class="pm-lad">' +
        [["Saved OrcaSlicer Settings", "Printer and nozzle first, then nozzle, then printer, then All Printers."],
         ["Matching Spoolman Extra Fields", "Only with that option ticked under Values From Spoolman."],
         ["Colour, Temperatures, Density and Cost", "From Spoolman's own fields."],
         ["The Base Preset", s.base + ", for everything else."]].map(function (x, i) {
          return '<li><span class="n">' + (i + 1) + '</span><span><b>' + esc(x[0]) + '</b><small>' + esc(x[1]) + '</small></span></li>';
        }).join("") + '</ol></div>';
    }
    $("pm-prev").innerHTML = h;
  }
  function draw(d, full) {
    I = d; C = d.cfg;
    if (full) {
      $("pm-on").checked = C.on; setRadio("pm-per", C.per); $("pm-name").value = C.name || PN; setRadio("pm-base", C.base); $("pm-sfx").checked = !!C.sfx; $("pm-extra").checked = !!C.extra_map;
      document.querySelectorAll("#pm-card [data-take]").forEach(function (x) { x.checked = C.take[x.dataset.take] !== false; });
      var sy = C.sync || {};
      $("pm-fs").checked = !!sy.on; setRadio("pm-fsa", sy.auto ? "auto" : "ask"); setRadio("pm-fss", sy.scope || "printer"); setRadio("pm-fsc", sy.clash || "ask");
    }
    if (!RV.hidden && RV.dataset.m !== "rn") rv();
    var opts = function (g) { return '<option value="">Choose a Printer Preset</option>' + d.groups.map(function (x) { return '<option' + (x === g ? " selected" : "") + '>' + esc(x) + '</option>'; }).join(""); };
    $("pm-prs").innerHTML = d.printers.length ? d.printers.map(function (p) {
      return '<div class="pm-pr" data-p="' + esc(p.id) + '"><label class="check-row"><input type="checkbox"' + (p.on ? " checked" : "") + '>' + esc(p.name) + '</label><select>' + opts(p.group) + '</select></div>' +
        '<div class="pm-nz">' + esc(p.group ? nz(p.nozzles) : "No OrcaSlicer printer preset matched. Choose one.") + '</div>';
    }).join("") : '<div class="hint">Add your printers on the Printer tab first.</div>';
    $("pm-mats").innerHTML = radio("pm-base") === "pick" ? (d.materials.length ? d.materials.map(function (m) {
      if (!m.opts.length) return '<div class="pm-mat"><span>' + esc(m.m) + '</span><select data-m="' + esc(m.m) + '" disabled><option value="">No OrcaSlicer preset matches ' + esc(m.m) + '</option></select></div>';
      return '<div class="pm-mat"><span>' + esc(m.m) + '</span><select data-m="' + esc(m.m) + '"><option value="">Printer\'s Own Preset</option>' +
        m.opts.map(function (o) { return '<option' + (o === m.pick ? " selected" : "") + '>' + esc(o) + '</option>'; }).join("") + '</select></div>';
    }).join("") : '<div class="hint">Spoolio lists your materials here once it has loaded your spools.</div>') : "";
    status(d); prev(d); look();
  }
  card.addEventListener("change", function () { look(); ask(); });
  $("pm-name").addEventListener("input", function () { nm(); ask(); });
  var ok = false;
  document.addEventListener("click", function (e) {
    if (!e.target.closest || !e.target.closest("#save")) return;
    var c = cur(), n = I && I.status && I.status.n;
    if (ok || !I || !I.api || !c.on || !n || c.name === (I.saved_name || PN)) { ok = false; return; }
    e.stopImmediatePropagation(); e.preventDefault();
    RV.dataset.m = "rn";
    RV.innerHTML = '<div class="pop" role="dialog" aria-modal="true"><b>Rename Your Presets?</b><div class="note">Spoolio will rename its ' + n + ' preset' + (n === 1 ? "" : "s") + ' in OrcaSlicer on the next sync. Projects saved with the old names keep their own copy of the filament settings, but lose their link to the Spoolio preset.</div>' +
      (I.old && I.sample ? '<div class="rn"><span>Before</span><b>' + esc(I.old) + '</b><span>After</span><b>' + esc(I.sample.name) + '</b></div>' : "") +
      '<div class="bar"><button type="button" class="ghost" data-rn="no">Cancel</button><button type="button" data-rn="yes">Rename and Save</button></div></div>';
    RV.hidden = false;
  }, true);
  $("pm-name").addEventListener("focus", function () { this.dataset.f = 1; });
  $("pm-nmr").addEventListener("click", function () { $("pm-name").value = PN; look(); ask(); });
  $("pm-chips").addEventListener("click", function (e) {
    var b = e.target.closest("[data-tok]"), x = $("pm-name");
    if (!b) return;
    var v = x.value, a = x.selectionStart == null ? v.length : x.selectionStart, z = x.selectionEnd == null ? a : x.selectionEnd, tok = "{" + b.dataset.tok + "}";
    if (!x.dataset.f) a = z = v.length;
    var pre = v.slice(0, a), post = v.slice(z), sep = pre && !/[\s\-–_·|,/@:(]$/.test(pre) ? " - " : "";
    if (b.dataset.tok === "printer" && pre && !/@\s*$/.test(pre)) sep = " @ ";
    x.value = pre + sep + tok + post;
    var at = (pre + sep + tok).length;
    x.focus(); x.setSelectionRange(at, at);
    look(); ask();
  });
  var RV = document.createElement("div");
  RV.id = "pm-rv"; RV.hidden = true; document.body.appendChild(RV);
  var RVO = {};
  function rv() {
    var fl = (I && I.fs) || [];
    RV.dataset.m = "rv";
    if (!fl.length) { RV.hidden = true; return; }
    RV.innerHTML = '<div class="pop" role="dialog" aria-modal="true"><b>OrcaSlicer Settings in Spoolman</b><div class="note">Settings saved from OrcaSlicer. Anything not listed comes from the base preset. Remove a setting to go back to the base value. Nozzle size values take priority over printer values, and printer values over All Printers values.</div>' +
      (fl.length > 1 ? '<div class="fa"><a data-fa="1">' + (fl.every(function (f) { return RVO[f.ent + ":" + f.id]; }) ? "Collapse All" : "Expand All") + '</a></div>' : "") +
      fl.map(function (f, i) {
        var g = {}, h = "", key = f.ent + ":" + f.id, on = fl.length === 1 || RVO[key];
        f.rows.forEach(function (r) { (g[r.sc] = g[r.sc] || []).push(r); });
        Object.keys(g).forEach(function (sc) {
          h += '<div class="grp">' + (sc === "*" ? "All Printers" : esc(sc) + " Only") + '</div><table>' + g[sc].map(function (r) {
            return '<tr><td>' + esc(r.label) + (r.own ? '<span title="Advanced Tuning sets this value, so this one is not used." style="margin-left:8px;padding:1px 7px;border-radius:9px;font-size:10.5px;font-weight:600;color:#e0a030;background:rgba(224,160,48,.14);cursor:help">Tuning Priority</span>' : "") + '<code>' + esc(r.k) + '</code></td><td class="v">' + esc(r.v) + '</td>' + (f.bad ? "" : '<td class="x" title="Remove" data-rm="' + i + '" data-sc="' + esc(sc) + '" data-k="' + esc(r.k) + '">&#x2715;</td>') + '</tr>';
          }).join("") + '</table>';
        });
        return '<div class="fp' + (on ? " open" : "") + '"><div class="fh" data-fp="' + esc(key) + '" role="button" tabindex="0" aria-expanded="' + !!on + '"><span class="ch">&#9656;</span><span class="d" style="background:#' + esc(f.c || "555555") + '"></span><span class="nm">' + esc(f.name) + '</span><span class="n">' + (f.bad ? "Can't Read" : f.rows.length + (f.rows.length === 1 ? " setting" : " settings")) + '</span>' + (f.bad ? "" : '<a data-rm="' + i + '">Reset All to Base</a>') + '</div><div class="fb">' +
          (f.bad ? '<div class="tm-warn"><span>Spoolio can\'t read all of this field, so it won\'t change it. Fix the OrcaSlicer Settings field in Spoolman.</span></div>' : "") + h + '</div></div>';
      }).join("") + '<div class="bar"><button type="button" data-rv="close">Done</button></div></div>';
    RV.hidden = false;
  }
  RV.addEventListener("click", function (e) {
    var rn = e.target.closest("[data-rn]");
    if (rn) { RV.hidden = true; if (rn.dataset.rn === "yes") { ok = true; $("save").click(); } return; }
    if (e.target === RV || e.target.closest('[data-rv="close"]')) { RV.hidden = true; return; }
    if (e.target.closest("[data-fa]")) {
      var all = !I.fs.every(function (f) { return RVO[f.ent + ":" + f.id]; });
      I.fs.forEach(function (f) { RVO[f.ent + ":" + f.id] = all; });
      rv(); return;
    }
    var x = e.target.closest("[data-rm]");
    var fp = !x && e.target.closest("[data-fp]");
    if (fp) { fpTog(fp); return; }
    if (!x) return;
    var f = I.fs[+x.dataset.rm];
    (x.closest("tr") || x.closest(".fp")).style.opacity = ".4";
    orca.postMessage({ type: "fs_remove", ent: f.ent, id: f.id, sc: x.dataset.sc || "", k: x.dataset.k || "", cfg: cur() });
  });
  function fpTog(h) {
    var p = h.parentNode, on = !p.classList.contains("open");
    p.classList.toggle("open", on); h.setAttribute("aria-expanded", on); RVO[h.dataset.fp] = on;
    var a = RV.querySelector("[data-fa]");
    if (a) a.textContent = I.fs.every(function (f) { return RVO[f.ent + ":" + f.id]; }) ? "Collapse All" : "Expand All";
  }
  RV.addEventListener("keydown", function (e) {
    var h = e.target.closest && e.target.closest("[data-fp]");
    if (h && e.target === h && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); fpTog(h); }
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !RV.hidden) RV.hidden = true; });
  card.addEventListener("click", function (e) {
    if (e.target.closest('[data-rv="open"]')) { e.preventDefault(); rv(); return; }
    var h = e.target.closest(".pm-sh");
    if (h && !e.target.closest(".pm-sw")) fold(h.parentNode);
  });
  card.addEventListener("keydown", function (e) {
    var h = e.target.closest(".pm-sh");
    if (h && e.target === h && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); fold(h.parentNode); }
  });
  document.querySelectorAll('input[name="spool-source"]').forEach(function (r) { r.addEventListener("change", look); });
  $("pm-now").addEventListener("click", function () { $("pm-st").textContent = "Syncing…"; orca.postMessage({ type: "presets_sync", cfg: cur() }); });
  window.__spoolioPresets = function () { return I && I.api ? cur() : null; };
  orca.onMessage(function (d) {
    if (!d) return;
    if (d.type === "presets_info" && d.view === "settings") draw(d, !I || d.full);
    else if (d.type === "show_view" && d.view === "settings") { I = null; orca.postMessage({ type: "presets_info" }); }
  });
  look();
  orca.postMessage({ type: "presets_info" });
