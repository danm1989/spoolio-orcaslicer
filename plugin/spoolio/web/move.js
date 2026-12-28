
  var T = null, st = "", busy = false, err = "", res = null, auto = false, want = false;
  var box = document.createElement("div");
  box.id = "tm"; box.hidden = true; document.body.appendChild(box);
  var W = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 2 21h20L12 3z"/><path d="M12 10v5M12 18h.01"/></svg>';
  var EX = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v6M12 16.5h.01"/></svg>';
  var OK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  var olds = function () { var o = []; (T.fields || []).forEach(function (f) { if (o.indexOf(f.key) < 0) o.push(f.key); }); return o; };
  var codes = function (a) { a = a.map(function (k) { return "<code>" + esc(k) + "</code>"; }); return a.length > 1 ? a.slice(0, -1).join(", ") + " and " + a[a.length - 1] : a.join(""); };
  var stuck = function () { return (T && T.skipped) || []; };
  function keeps() {
    var k = (T && T.kept) || [];
    return k.length ? '<div class="tm-warn">' + EX + '<div><span>Spoolio won\'t delete an old field that holds a value missing from your OrcaSlicer Settings.</span>' +
      '<ul translate="no">' + k.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + '</ul><span>To copy a value across, open Edit Spool, OrcaSlicer Settings. Once you no longer need a field, you can delete it in Spoolman.</span></div></div>' : "";
  }
  function left() {
    var s = stuck();
    return s.length ? '<div class="tm-warn">' + W + '<div><span>Spoolio can\'t read the OrcaSlicer Settings in Spoolman for these, so it won\'t change them. They keep using the old tuning fields.</span>' +
      '<ul translate="no">' + s.map(function (x) { return "<li>" + esc(x.name) + "</li>"; }).join("") + '</ul><span>Fix that field in Spoolman, then open Settings again and select Move Values.</span></div></div>' : "";
  }
  function note() {
    var n = document.getElementById("pm-tm");
    if (!n) return;
    var on = T && !T.off && (T.n || (T.fields || []).length || (T.kept || []).length || stuck().length);
    n.hidden = !on;
    var warn = function (t) { return '<div class="tm-warn">' + W + '<span>' + t + '</span></div>'; };
    n.innerHTML = !on ? "" : (T.n
      ? warn(plural(T.n, "tuning value") + (T.n === 1 ? " still uses" : " still use") + ' the old tuning fields. Spoolio reads them for now. <a href="#" data-tm="open">Move Values</a>')
      : (!stuck().length && (T.fields || []).length ? warn('The old tuning fields are still in Spoolman. Spoolio no longer uses them. <a href="#" data-tm="open">Delete Old Fields</a>') : "") + keeps()) + left();
  }
  function bar(b) { return '<div class="bar">' + b + '</div>'; }
  function draw() {
    if (!st) { box.hidden = true; box.innerHTML = ""; return; }
    var h = "", e = err ? '<div class="err">' + esc(err) + '</div>' : "", dis = busy ? " disabled" : "";
    if (st === "ask" && !T.n && stuck().length) {
      h = '<b class="t">Tuning Values Not Moved</b>' + left() + e + bar('<button class="pri" data-tm="later">Done</button>');
    } else if (st === "ask") {
      h = '<b class="t">Move Tuning Values Into OrcaSlicer Settings</b><div class="tm-warn">' + W + '<span>Advanced Tuning is now part of Save OrcaSlicer Settings. ' +
        plural(T.n, "value") + (T.n === 1 ? " is" : " are") + ' still in the old tuning fields.</span></div>' +
        '<table><tr><th>Setting</th><th class="n">Used By</th><th>Moves To</th></tr>' + T.rows.map(function (r) {
          var u = [r.fil ? plural(r.fil, "filament") : "", r.spool ? plural(r.spool, "spool") : ""].filter(Boolean).join(", ");
          return '<tr><td>' + esc(r.label) + '</td><td class="n">' + u + '</td><td>' + esc((r.to || []).join(", ")) + '</td></tr>';
        }).join("") + '</table><div class="ok">' + OK + '<span>Your presets stay the same. Spoolio already uses these values the same way.</span></div>' +
        (T.hidden ? '<div class="note">' + plural(T.hidden, "saved OrcaSlicer setting") + (T.hidden === 1 ? " is" : " are") + ' replaced by the tuning value, as tuning took priority before.</div>' : "") + left() +
        '<div class="note">Your old fields stay in Spoolman until you delete them. Until you move, Spoolio keeps reading them, so nothing is lost.</div>' + e +
        bar('<button class="ghost" data-tm="later"' + dis + '>Not Now</button><button class="pri" data-tm="move"' + dis + '>' + (busy ? "Moving…" : "Move Values") + '</button>');
    } else if (st === "moved") {
      var f = stuck().length ? [] : olds();
      h = '<b class="t">Tuning Values Moved</b><div class="ok">' + OK + '<span>' + plural(res.n || 0, "value") + ' moved into your OrcaSlicer Settings. Edit them in Edit Spool, OrcaSlicer Settings.</span></div>' + left() + keeps() +
        (f.length ? '<div class="note">' + (f.length > 1 ? "The old fields " + codes(f) + " are still in Spoolman. Spoolio no longer uses them, so you can delete them now, or later from Settings." : "The old field " + codes(f) + " is still in Spoolman. Spoolio no longer uses it, so you can delete it now, or later from Settings.") + '</div>' : "") + e +
        bar(f.length ? '<button class="ghost" data-tm="close">Keep Old Fields</button><button class="del" data-tm="ask-del">Delete Old Fields</button>' : '<button class="pri" data-tm="close">Done</button>');
    } else if (st === "del") {
      h = '<b class="t">Delete Old Fields?</b><div class="tm-warn">' + W + '<span>This deletes ' + codes(olds()) + ' from Spoolman, along with every value stored there on your filaments and spools. It can\'t be undone.</span></div>' +
        (keeps() || '<div class="note">Your tuning is already in your OrcaSlicer Settings, so Spoolio won\'t lose anything.</div>') + e +
        bar('<button class="ghost" data-tm="close"' + dis + '>Cancel</button><button class="del" data-tm="delete"' + dis + '>' + (busy ? "Deleting…" : "Delete Fields") + '</button>');
    } else if (st === "gone") {
      h = '<b class="t">Old Fields Deleted</b><div class="ok">' + OK + '<span>Removed ' + plural(res.n || 0, "field") + ' from Spoolman.</span></div>' + keeps() + bar('<button class="pri" data-tm="close">Done</button>');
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
    if (a === "open") {
      ev.preventDefault();
      if (T && T.n) open("ask");
      else { want = true; orca.postMessage({ type: "tm_scan" }); }
    }
    else if (a === "later" || a === "close") shut();
    else if (a === "move") { busy = true; err = ""; draw(); orca.postMessage({ type: "tm_apply" }); }
    else if (a === "ask-del") open("del");
    else if (a === "delete") { busy = true; err = ""; draw(); orca.postMessage({ type: "tm_delete" }); }
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && st) shut(); });
  orca.onMessage(function (m) {
    if (!m) return;
    if (m.type === "spools" && m.ok && !auto) { auto = true; orca.postMessage({ type: "tm_scan", auto: true }); }
    else if (m.type === "show_view" && m.view === "settings") { want = false; orca.postMessage({ type: "tm_scan" }); }
    else if (m.type === "tm") {
      T = m; note();
      if (want) { want = false; if (!st && (m.n || stuck().length || (m.fields || []).length)) open(m.n || stuck().length ? "ask" : "del"); }
      else if (m.auto && (m.n || (m.legacy && stuck().length)) && !st) open("ask");
    }
    else if (m.type === "tm_moved" && st) {
      busy = false;
      if (!m.ok) { err = m.error || "Spoolman didn't accept it."; draw(); return; }
      res = m; T.n = 0; T.fields = m.fields || []; T.kept = m.kept || []; T.rows = []; T.skipped = m.skipped || []; note(); st = "moved"; draw();
    } else if (m.type === "tm_deleted" && st) {
      busy = false;
      if (!m.ok) { err = m.error || "Spoolman didn't accept it."; draw(); return; }
      res = m; T.fields = []; T.kept = m.kept || []; note(); st = "gone"; draw();
    }
  });
