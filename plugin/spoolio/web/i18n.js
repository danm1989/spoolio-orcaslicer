
(function () {
  var D = window.__spoolioI18n, map = null, pats = [], seen = new WeakMap(), at = new WeakMap(), used = false;
  var ATTR = ["placeholder", "title", "aria-label"], SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1 };
  var rx = function (s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); };
  function load(code) {
    var c = code === "orca" ? D.orca : code;
    map = D.maps[c] || null; pats = [];
    if (map) { used = true; Object.keys(map).forEach(function (k) {
      if (k.indexOf("{") < 0) return;
      var names = [], re = rx(k).replace(/\\\{(\w+)\\\}/g, function (_, n) { names.push(n); return "(.+?)"; });
      if (names.length) pats.push([new RegExp("^" + re + "$"), names, map[k]]);
    }); }
    document.documentElement.lang = map ? c.split("_")[0] : "en";
  }
  function tr(s) {
    var k = s.trim().replace(/\s+/g, " ");
    if (!map || !k) return s;
    var v = map[k];
    if (v === undefined) for (var i = 0; i < pats.length; i++) {
      var m = pats[i][0].exec(k);
      if (!m) continue;
      var o = {}; pats[i][1].forEach(function (n, j) { o[n] = m[j + 1]; });
      v = pats[i][2].replace(/\{(\w+)\}/g, function (a, n) { return n in o ? o[n] : a; });
      break;
    }
    return v ? s.match(/^\s*/)[0] + v + s.match(/\s*$/)[0] : s;
  }
  function text(n) {
    var r = seen.get(n), cur = n.nodeValue, orig = r && cur === r[1] ? r[0] : cur, out = tr(orig);
    if (out === orig && !r) return;
    seen.set(n, [orig, out]);
    if (cur !== out) n.nodeValue = out;
  }
  function attrs(e) {
    for (var i = 0; i < ATTR.length; i++) {
      var a = ATTR[i];
      if (!e.hasAttribute(a)) continue;
      var m = at.get(e) || {}, cur = e.getAttribute(a), r = m[a], orig = r && cur === r[1] ? r[0] : cur, out = tr(orig);
      if (out === orig && !r) continue;
      m[a] = [orig, out]; at.set(e, m);
      if (cur !== out) e.setAttribute(a, out);
    }
  }
  var skip = function (e) { return SKIP[e.nodeName] || e.getAttribute("translate") === "no"; };
  function walk(root, checked) {
    var p = root.nodeType === 3 ? root.parentElement : root;
    if (!p || (!checked && p.closest('[translate="no"], script, style, textarea'))) return;
    if (root.nodeType === 3) return text(root);
    if (root.nodeType !== 1) return;
    attrs(root);
    var w = document.createTreeWalker(root, 5, { acceptNode: function (n) { return n.nodeType === 1 && skip(n) ? 2 : 1; } }), n;
    while ((n = w.nextNode())) n.nodeType === 3 ? text(n) : attrs(n);
  }
  new MutationObserver(function (ms) {
    if (!used) return;
    for (var i = 0; i < ms.length; i++) {
      var m = ms[i];
      if (m.type === "childList") for (var j = 0; j < m.addedNodes.length; j++) walk(m.addedNodes[j]);
      else if (m.type === "characterData") walk(m.target);
      else if (!m.target.closest('[translate="no"]')) attrs(m.target);
    }
  }).observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTR });
  window.__spoolioLang = function (code) {
    var c = code === "orca" ? D.orca : code;
    if (c === D.shown) return;
    D.shown = c; load(code);
    if (used && document.body) walk(document.body, true);
  };
  window.__spoolioT = tr;
  D.shown = D.cur === "orca" ? D.orca : D.cur;
  load(D.cur);
})();
