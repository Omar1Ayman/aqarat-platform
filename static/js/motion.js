/* حركة هادئة: ظهور عند التمرير، رأس متحرك، انتقال صفحات، بارالاكس خفيف. تحترم prefers-reduced-motion ولا تعتمد على اتجاه الصفحة. */
(function () {
  "use strict";
  var d = document, root = d.documentElement;
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var staff = d.body.classList.contains("staff-area");

  // رأس الصفحة: ظل وانكماش عند التمرير
  var header = d.getElementById("site-header");
  if (header) {
    var tick = false;
    var onScroll = function () {
      if (tick) return; tick = true;
      requestAnimationFrame(function () { header.classList.toggle("is-scrolled", window.scrollY > 24); tick = false; });
    };
    window.addEventListener("scroll", onScroll, { passive: true }); onScroll();
  }
  if (reduce) return;
  root.classList.add("motion");

  // ظهور تدريجي للعناصر
  var sel = ".section-head, .card, .unit-card, .project-card, .step, .feature-card, .trust-item, .faq-item, .kpi, .dash-box, .box, .task, .post-card, .story-copy, .story-media, .cta-inner, .quote-card";
  var els = [].slice.call(d.querySelectorAll(sel)).filter(function (e) { return !e.closest(".search-dialog") && !e.classList.contains("reveal"); });
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add("mo-in"); io.unobserve(en.target); } });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    els.forEach(function (el) {
      var sib = el.parentElement ? [].indexOf.call(el.parentElement.children, el) : 0;
      el.style.setProperty("--mo-d", Math.min(sib, 6) * 70 + "ms");
      var r = el.getBoundingClientRect();
      if (r.top < window.innerHeight * 0.92) { el.classList.add("mo-in"); return; } // داخل الشاشة: لا إخفاء
      el.classList.add("mo");
      io.observe(el);
    });
  }

  // بارالاكس خفيف لصورة الهيرو
  var hero = d.querySelector(".hero-img");
  if (hero && !staff) {
    var t2 = false;
    window.addEventListener("scroll", function () {
      if (t2) return; t2 = true;
      requestAnimationFrame(function () {
        var y = Math.min(window.scrollY, 700);
        hero.style.setProperty("--py", (y * 0.12).toFixed(1) + "px"); t2 = false;
      });
    }, { passive: true });
  }

  // انتقال بين الصفحات: تلاشٍ سريع قبل الانتقال
  d.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (a.target && a.target !== "_self") return;
    if (a.hasAttribute("download") || a.getAttribute("href").charAt(0) === "#") return;
    var u; try { u = new URL(a.href, location.href); } catch (x) { return; }
    if (u.origin !== location.origin || u.pathname === location.pathname && u.search === location.search) return;
    if (/\.(pdf|csv|zip)$/i.test(u.pathname) || /\/(export|logout)\//.test(u.pathname)) return;
    root.classList.add("page-leaving");
  });
  window.addEventListener("pageshow", function () { root.classList.remove("page-leaving"); });
})();
