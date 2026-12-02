// بحث سريع (Ctrl/Cmd+K أو أيقونة البحث). بدون مكتبات، متوافق مع CSP.
(function () {
  "use strict";
  var dlg = document.getElementById("search-dialog");
  var openBtn = document.getElementById("search-open");
  if (!dlg || !openBtn || typeof dlg.showModal !== "function") { if (openBtn) openBtn.hidden = true; return; }
  var input = document.getElementById("search-input"), out = document.getElementById("search-results");
  var timer = null, seq = 0;
  function open() { if (!dlg.open) dlg.showModal(); input.focus(); input.select(); }
  function close() { if (dlg.open) dlg.close(); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function fmt(n) { return n ? Number(n).toLocaleString("en-US") + " " + dlg.dataset.sar : ""; }
  function group(title, rows) {
    if (!rows.length) return null;
    var box = el("div", "sd-group"); box.appendChild(el("p", "sd-title", title));
    rows.forEach(function (r) {
      var a = el("a", "sd-item"); a.href = r.url;
      var left = el("span", "sd-main"); left.appendChild(el("strong", null, r.name)); left.appendChild(el("small", null, r.sub));
      a.appendChild(left); a.appendChild(el("span", "sd-price", fmt(r.price))); box.appendChild(a);
    });
    return box;
  }
  function render(data) {
    out.textContent = "";
    var g1 = group(dlg.dataset.projects, data.projects || []), g2 = group(dlg.dataset.units, data.units || []);
    if (g1) out.appendChild(g1); if (g2) out.appendChild(g2);
    if (!g1 && !g2) out.appendChild(el("p", "sd-empty", dlg.dataset.empty));
  }
  function run() {
    var q = input.value.trim();
    if (q.length < 2) { out.textContent = ""; return; }
    var my = ++seq;
    fetch(dlg.dataset.api + "?q=" + encodeURIComponent(q), { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (d) { if (my === seq) render(d); })
      .catch(function () {});
  }
  input.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(run, 180); });
  openBtn.addEventListener("click", open);
  document.getElementById("search-close").addEventListener("click", close);
  dlg.addEventListener("click", function (e) { if (e.target === dlg) close(); });
  document.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && (e.key === "k" || e.key === "K")) { e.preventDefault(); open(); }
    else if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName || "")) { e.preventDefault(); open(); }
  });
})();
