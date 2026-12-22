
(function () {
  var host = window.orca;
  var handlers = [];
  host.onMessage(function (data) {
    handlers.forEach(function (handler) {
      try { handler(data); } catch (err) { console.error(err); }
    });
  });
  function bridge(tag) {
    return {
      postMessage: function (message) {
        host.postMessage(tag ? Object.assign({}, message, { view: tag }) : message);
      },
      onMessage: function (handler) { handlers.push(handler); },
    };
  }
  window.__spoolio = { main: bridge(null), settings: bridge("settings") };

  var pgT = new WeakMap();
  window.esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  window.plural = function (n, w) { return n + " " + w + (n === 1 ? "" : "s"); };
  window.pgIn = function (el, back) {
    if (!el) return;
    clearTimeout(pgT.get(el));
    el.classList.remove("pg-r", "pg-l");
    Array.prototype.forEach.call(el.children, function (c, i) { c.classList.add("pg-s"); c.style.setProperty("--i", Math.min(i, 10)); });
    void el.offsetWidth;
    el.classList.add(back ? "pg-l" : "pg-r");
    pgT.set(el, setTimeout(function () { el.classList.remove("pg-r", "pg-l"); }, 900));
  };

  var navWant = null, navT = 0, navS = null, navP = [];
  function navIn() { return !document.getElementById("view-settings").classList.contains("view-hidden"); }
  window.navOn = function (t) {
    var bar = document.getElementById("tabs");
    if (!bar) return;
    if (navIn() && t !== "appearance" && t !== "settings") {
      var sb = document.querySelector("#tabs-set button.on");
      t = sb && sb.dataset.st === "appearance" ? "appearance" : "settings";
    }
    bar.querySelectorAll("button").forEach(function (b) { b.classList.toggle("on", b.dataset.tab === t); });
    navProgShow();
    if (window.glide) requestAnimationFrame(function () { glide(bar); });
  };
  window.navPick = function (t) { navWant = t; };
  window.navTake = function () { var t = navWant; navWant = null; return t; };
  window.navCount = function (n) {
    var c = document.getElementById("tab-count");
    if (!c) return;
    c.textContent = n;
    c.hidden = !n;
  };
  function navProgShow() {
    var el = document.getElementById("nav-prog"), on = document.querySelector("#tabs button.on");
    el.hidden = !navP.length || (on && on.dataset.tab === "printer");
  }
  window.navProg = function (list) {
    navP = list;
    var el = document.getElementById("nav-prog"), j = list[0];
    if (j) el.innerHTML = '<span class="ring" style="--p:' + (j.pct || 0) + '"></span>' + esc(j.name) + ' ' +
      (j.pct === null ? '<span class="mt">' + esc(j.state) + '</span>' : '<b>' + j.pct + '%</b>' + (j.left ? '<span class="mt">' + esc(j.left) + ' <span>left</span></span>' : "")) +
      (list.length > 1 ? '<span class="more">+' + (list.length - 1) + '</span>' : "");
    navProgShow();
  };
  window.navSrc = function (d) {
    navS = { ok: !!d.ok, name: d.src_name || navS && navS.name || "Spoolman", where: d.src_where !== undefined ? d.src_where : navS && navS.where || "", ver: d.src_ver !== undefined ? d.src_ver : navS && navS.ver || "",
      at: d.ok ? Date.now() : navS && navS.at || 0 };
    var b = document.getElementById("nav-src");
    b.classList.remove("wait");
    b.classList.toggle("bad", !navS.ok);
    b.setAttribute("aria-label", navS.name + ": " + (navS.ok ? "Connected" : "Can't Reach It"));
    if (!document.getElementById("nav-card").hidden) navCard(true);
  };
  function navAgo() {
    var m = Math.floor((Date.now() - navS.at) / 60000);
    return m < 1 ? "just now" : m + " min ago";
  }
  function navCard(on) {
    var c = document.getElementById("nav-card"), b = document.getElementById("nav-src");
    clearTimeout(navT);
    if (!on || !navS) { c.hidden = true; b.classList.remove("open"); return; }
    c.className = navS.ok ? "" : "bad";
    c.innerHTML = '<div class="h"><i></i>' + esc(navS.name) + (navS.ver ? ' <span class="v">v' + esc(navS.ver) + '</span>' : "") + '<span class="st">' + (navS.ok ? "Connected" : "Can't Reach It") + '</span></div>' +
      (navS.where ? '<div class="u">' + esc(navS.where) + '</div>' : "") +
      (navS.ok ? '<div>Updated ' + navAgo() + '.</div>' :
        (navS.at ? '<div>Last updated ' + navAgo() + '.</div>' : "") +
        '<button data-a="retry">Try Again</button>');
    c.hidden = false;
    b.classList.add("open");
    var r = b.getBoundingClientRect();
    c.style.left = Math.max(8, r.right - c.offsetWidth) + "px";
    c.style.top = (r.bottom + 10) + "px";
  }
  function navLater() { clearTimeout(navT); navT = setTimeout(function () { navCard(false); }, 220); }
  document.addEventListener("DOMContentLoaded", function () {
    var b = document.getElementById("nav-src"), c = document.getElementById("nav-card");
    b.addEventListener("mouseenter", function () { navCard(true); });
    b.addEventListener("mouseleave", navLater);
    b.addEventListener("click", function () { navCard(c.hidden); });
    c.addEventListener("mouseenter", function () { clearTimeout(navT); });
    c.addEventListener("mouseleave", navLater);
    c.addEventListener("click", function (e) {
      if (!e.target.closest('[data-a="retry"]')) return;
      navCard(false);
      document.getElementById("sync-btn").click();
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") navCard(false); });
    document.getElementById("tabs").addEventListener("click", function (e) {
      var t = e.target.closest("button");
      if (!t) return;
      var set = t.classList.contains("nav-set"), st = t.dataset.tab === "appearance" ? "appearance" : "general";
      if (set && navIn()) {
        var sb = document.querySelector('#tabs-set button[data-st="' + st + '"]');
        if (sb && !sb.classList.contains("on")) sb.click();
      } else if (set) {
        navWant = st;
        document.getElementById("settings-btn").click();
      } else if (navIn()) {
        window.__spoolio.settings.postMessage({ type: "cancel" });
      }
    });
  });

  window.glide = function (bar) {
    if (!bar || !bar.offsetWidth) return;
    var on = bar.querySelector("button.on:not([hidden])"), ind = bar.querySelector(".ind");
    if (!ind) {
      ind = document.createElement("span");
      ind.className = "ind";
      bar.insertBefore(ind, bar.firstChild);
      if (window.ResizeObserver) new ResizeObserver(function () { glide(bar); }).observe(bar);
    }
    bar.classList.add("glide");
    ind.hidden = !on;
    if (!on) return;
    ind.style.left = on.offsetLeft + "px";
    ind.style.width = on.offsetWidth + "px";
    if (!bar.classList.contains("glide-on")) { void ind.offsetWidth; bar.classList.add("glide-on"); }
  };

  handlers.push(function (data) {
    if (!data || data.type !== "show_view") return;
    var settings = data.view === "settings";
    if (settings === document.getElementById("view-settings").classList.contains("view-hidden"))
      pgIn(document.getElementById(settings ? "view-settings" : "view-main"), !settings);
    document.getElementById("view-main").classList.toggle("view-hidden", settings);
    document.getElementById("view-settings").classList.toggle("view-hidden", !settings);
    document.getElementById("actions-main").classList.toggle("view-hidden", settings);
    document.getElementById("sync-wrap").classList.toggle("view-hidden", settings);
    if (!settings && window.navMain) navMain();
    document.getElementById("actions-settings").classList.toggle("view-hidden", !settings);
    if (!settings) return;
    // Reset the form to the saved values each time Settings is opened, so
    // edits abandoned with Cancel don't linger.
    var url = document.getElementById("url");
    url.value = data.url || url.placeholder;
    url.dispatchEvent(new Event("input"));
    document.getElementById("low-stock").value = data.low_stock;
    document.getElementById("plate-check").checked = data.plate_check !== false;
    if (data.plate_margin !== undefined) document.getElementById("plate-margin").value = data.plate_margin;
    var src = document.querySelector('input[name="spool-source"][value="' + (data.source || "spoolman") + '"]');
    if (src) { src.checked = true; src.dispatchEvent(new Event("change")); }
    var mode = document.querySelector('input[name="weight-display"][value="' + (data.weight_display || "both") + '"]');
    if (mode) { mode.checked = true; mode.dispatchEvent(new Event("change")); }
    document.getElementById("show-cart").checked = data.show_cart === true;
    var cols = document.querySelector('input[name="spool-cols"][value="' + (data.spool_columns === 2 ? 2 : 1) + '"]');
    if (cols) { cols.checked = true; cols.dispatchEvent(new Event("change")); }
    var prog = data.progress || {};
    document.getElementById("prog-finish").checked = prog.finish !== false;
    document.getElementById("prog-slot").checked = prog.slot !== false;
    var idle = document.querySelector('input[name="progress-idle"][value="' + (prog.idle === "hide" ? "hide" : "line") + '"]');
    if (idle) idle.checked = true;
    var progOn = document.getElementById("show-progress");
    progOn.checked = prog.on !== false;
    progOn.dispatchEvent(new Event("change"));
    var st = data.stats || {};
    if (data.cur_code) document.getElementById("cur-code").textContent = data.cur_code;
    var cur = document.querySelector('input[name="stats-cur"][value="' + (st.cur || "spoolman") + '"]');
    if (cur) cur.checked = true;
    var stOn = document.getElementById("show-stats");
    stOn.checked = st.on !== false;
    stOn.dispatchEvent(new Event("change"));
    document.getElementById("update-status").textContent = "";
  });
})();
