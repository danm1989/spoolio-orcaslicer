
  var T = null, st = "", busy = false, err = "", res = null, auto = false;
  var box = document.createElement("div");
  box.id = "tm"; box.hidden = true; document.body.appendChild(box);
  var W = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 2 21h20L12 3z"/><path d="M12 10v5M12 18h.01"/></svg>';
  var OK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  var olds = function () { var o = []; (T.fields || []).forEach(function (f) { if (o.indexOf(f.key) < 0) o.push(f.key); }); return o; };
  var codes = function (a) { a = a.map(function (k) { return "<code>" + esc(k) + "</code>"; }); return a.length > 1 ? a.slice(0, -1).join(", ") + " and " + a[a.length - 1] : a.join(""); };
  function note() {
    var n = document.getElementById("pm-tm");
    if (!n) return;
    var on = T && !T.off && (T.n || (T.fields || []).length);
    n.hidden = !on;
    n.innerHTML = !on ? "" : '<div class="tm-warn">' + W + '<span>' + (T.n
      ? plural(T.n, "tuning value") + (T.n === 1 ? " still uses" : " still use") + ' the old tuning fields. Spoolio reads them for now. <a href="#" data-tm="open">Move Values</a>'
      : 'The old tuning fields are still in Spoolman. Spoolio no longer uses them. <a href="#" data-tm="open">Delete Old Fields</a>') + '</span></div>';
  }
  function bar(b) { return '<div class="bar">' + b + '</div>'; }
  function draw() {
    if (!st) { box.hidden = true; box.innerHTML = ""; return; }
    var h = "", e = err ? '<div class="err">' + esc(err) + '</div>' : "", dis = busy ? " disabled" : "";
    if (st === "ask") {
      h = '<b class="t">Move Tuning Values Into OrcaSlicer Settings</b><div class="tm-warn">' + W + '<span>Advanced Tuning is now part of Save OrcaSlicer Settings. ' +
        plural(T.n, "value") + (T.n === 1 ? " is" : " are") + ' still in the old tuning fields.</span></div>' +
        '<table><tr><th>Setting</th><th class="n">Used By</th><th>Moves To</th></tr>' + T.rows.map(function (r) {
          var u = [r.fil ? plural(r.fil, "filament") : "", r.spool ? plural(r.spool, "spool") : ""].filter(Boolean).join(", ");
          return '<tr><td>' + esc(r.label) + '</td><td class="n">' + u + '</td><td>' + esc((r.to || []).join(", ")) + '</td></tr>';
        }).join("") + '</table><div class="ok">' + OK + '<span>Your presets stay the same. Spoolio already uses these values the same way.</span></div>' +
        (T.hidden ? '<div class="note">' + plural(T.hidden, "saved OrcaSlicer setting") + (T.hidden === 1 ? " is" : " are") + ' replaced by the tuning value, as tuning took priority before.</div>' : "") +
        '<div class="note">Your old fields stay in Spoolman until you delete them. Until you move, Spoolio keeps reading them, so nothing is lost.</div>' + e +
        bar('<button class="ghost" data-tm="later"' + dis + '>Not Now</button><button class="pri" data-tm="move"' + dis + '>' + (busy ? "Moving…" : "Move Values") + '</button>');
    } else if (st === "moved") {
      var f = olds();
      h = '<b class="t">Tuning Values Moved</b><div class="ok">' + OK + '<span>' + plural(res.n || 0, "value") + ' moved into your OrcaSlicer Settings. Edit them in Edit Spool, OrcaSlicer Settings.</span></div>' +
        (f.length ? '<div class="note">The old fields ' + codes(f) + ' are still in Spoolman. Spoolio no longer uses them, so you can delete them now, or later from Settings.</div>' : "") + e +
        bar(f.length ? '<button class="ghost" data-tm="close">Keep Old Fields</button><button class="del" data-tm="ask-del">Delete Old Fields</button>' : '<button class="pri" data-tm="close">Done</button>');
    } else if (st === "del") {
      h = '<b class="t">Delete Old Fields?</b><div class="tm-warn">' + W + '<span>This deletes ' + codes(olds()) + ' from Spoolman, along with their values on every filament and spool. It can\'t be undone.</span></div>' +
        '<div class="note">Your tuning is already in your OrcaSlicer Settings, so Spoolio won\'t lose anything.</div>' + e +
        bar('<button class="ghost" data-tm="close"' + dis + '>Cancel</button><button class="del" data-tm="delete"' + dis + '>' + (busy ? "Deleting…" : "Delete Fields") + '</button>');
    } else if (st === "gone") {
      h = '<b class="t">Old Fields Deleted</b><div class="ok">' + OK + '<span>Removed ' + plural(res.n || 0, "field") + ' from Spoolman.</span></div>' + bar('<button class="pri" data-tm="close">Done</button>');
    }
    box.innerHTML = '<div class="pop" role="dialog" aria-modal="true">' + h + '</div>';
    box.hidden = false;
  }
  function open(s) { st = s; err = ""; busy = false; draw(); }
  function shut() {
    if (st === "ask" && !busy) orca.postMessage({ type: "tm_later" });
    if (!busy) { st = ""; draw(); }
  }
  document.addEventListener("click", function (ev) {
    var t = ev.target.closest ? ev.target.closest("[data-tm]") : null;
    if (ev.target === box) { shut(); return; }
    if (!t) return;
    var a = t.dataset.tm;
    if (a === "open") { ev.preventDefault(); if (T) open(T.n ? "ask" : "del"); }
    else if (a === "later" || a === "close") shut();
    else if (a === "move") { busy = true; err = ""; draw(); orca.postMessage({ type: "tm_apply" }); }
    else if (a === "ask-del") open("del");
    else if (a === "delete") { busy = true; err = ""; draw(); orca.postMessage({ type: "tm_delete" }); }
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && st) shut(); });
  orca.onMessage(function (m) {
    if (!m) return;
    if (m.type === "spools" && m.ok && !auto) { auto = true; orca.postMessage({ type: "tm_scan", auto: true }); }
    else if (m.type === "show_view" && m.view === "settings") orca.postMessage({ type: "tm_scan" });
    else if (m.type === "tm") { T = m; note(); if (m.auto && m.n && !st) open("ask"); }
    else if (m.type === "tm_moved" && st) {
      busy = false;
      if (!m.ok) { err = m.error || "Spoolman didn't accept it."; draw(); return; }
      res = m; T.n = 0; T.fields = m.fields || []; T.rows = []; note(); st = "moved"; draw();
    } else if (m.type === "tm_deleted" && st) {
      busy = false;
      if (!m.ok) { err = m.error || "Spoolman didn't accept it."; draw(); return; }
      res = m; T.fields = []; note(); st = "gone"; draw();
    }
  });
