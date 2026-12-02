// تفاعلات الواجهة: بدون مكتبات وبدون معالجات inline (متوافق مع CSP). كل شيء تحسين تدريجي.
(function () {
  "use strict";
  var doc = document, root = doc.documentElement;
  var reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var EN = root.lang === "en";
  function $(s, c) { return (c || doc).querySelector(s); }
  function $$(s, c) { return Array.prototype.slice.call((c || doc).querySelectorAll(s)); }

  // 1) الرأس: يصبح صلباً بعد التمرير فوق الواجهة
  var header = $("#site-header");
  if (header) {
    var onScroll = function () { header.classList.toggle("is-scrolled", window.scrollY > 24); };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // 2) القائمة: إغلاق بـ Esc وعند اختيار رابط، وإغلاق «المزيد» عند النقر خارجها
  var toggle = $("#nav-toggle");
  function closeNav() {
    if (!doc.body.classList.contains("nav-open")) return;
    doc.body.classList.remove("nav-open");
    if (toggle) { toggle.setAttribute("aria-expanded", "false"); }
  }
  doc.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    closeNav();
    $$("details.nav-more[open]").forEach(function (d) { if (!(window.matchMedia && window.matchMedia("(max-width: 900px)").matches)) d.open = false; });
  });
  doc.addEventListener("click", function (e) {
    var link = e.target.closest && e.target.closest(".main-nav a");
    if (link) closeNav();
    $$("details.nav-more[open]").forEach(function (d) { if (!d.contains(e.target) && !(window.matchMedia && window.matchMedia("(max-width: 900px)").matches)) d.open = false; });
  });

  // القائمة المنسدلة «المزيد» تُعرض مفتوحة دائماً داخل قائمة الجوال
  if (window.matchMedia && window.matchMedia("(max-width: 900px)").matches) {
    $$("details.nav-more").forEach(function (d) { d.open = true; });
  }

  // 3) ظهور تدريجي + عدّ الأرقام
  function countUp(el) {
    var raw = el.getAttribute("data-count-text") || el.getAttribute("data-count") || el.textContent;
    var m = /^(\D*?)(\d[\d,]*)(.*)$/.exec(String(raw).trim());
    if (!m || reduced) return;
    var target = parseInt(m[2].replace(/,/g, ""), 10);
    if (!isFinite(target) || target > 1e7) return;
    var t0 = null, dur = 1100;
    function step(ts) {
      if (t0 === null) t0 = ts;
      var p = Math.min(1, (ts - t0) / dur), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = m[1] + Math.round(target * eased).toLocaleString("en-US") + m[3];
      if (p < 1) requestAnimationFrame(step); else el.textContent = raw;
    }
    el.textContent = m[1] + "0" + m[3];
    requestAnimationFrame(step);
  }
  var reveals = $$(".reveal");
  if ("IntersectionObserver" in window && !reduced) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        en.target.classList.add("is-in");
        $$("[data-count-text]", en.target).forEach(countUp);
        io.unobserve(en.target);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    reveals.forEach(function (el, i) { el.style.setProperty("--d", ((i % 4) * 70) + "ms"); io.observe(el); });
    var hs = $$(".hero-stats dd[data-count]");
    if (hs.length) { var io2 = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { countUp(e.target); io2.unobserve(e.target); } }); }); hs.forEach(function (n) { io2.observe(n); }); }
  } else { reveals.forEach(function (el) { el.classList.add("is-in"); }); }

  // 4) فيديو الواجهة: لا يعمل مع تقليل الحركة أو توفير البيانات أو اتصال بطيء
  var video = $("[data-hero-video]"), vbtn = $("[data-hero-toggle]");
  if (video) {
    var conn = navigator.connection || {};
    var saver = conn.saveData || /(^|-)2g$/.test(conn.effectiveType || "");
    if (!reduced && !saver) {
      video.preload = "auto";
      var p = video.play();
      if (p && p.catch) p.catch(function () {});
      if (vbtn) {
        vbtn.hidden = false;
        vbtn.addEventListener("click", function () {
          var paused = !video.paused;
          if (paused) video.pause(); else video.play();
          vbtn.setAttribute("aria-pressed", paused ? "true" : "false");
        });
      }
    }
  }

  // 5) معرض الصور: نافذة <dialog> مع تنقل بالأسهم
  var items = $$("[data-lightbox]");
  if (items.length && typeof HTMLDialogElement !== "undefined") {
    var dlg = doc.createElement("dialog");
    dlg.className = "lightbox";
    dlg.setAttribute("aria-label", EN ? "Image gallery" : "معرض الصور");
    dlg.innerHTML = '<button type="button" class="lb-btn lb-close" aria-label="' + (EN ? "Close" : "إغلاق") + '">✕</button>' +
      '<button type="button" class="lb-btn lb-prev" aria-label="' + (EN ? "Previous" : "السابقة") + '">‹</button>' +
      '<div class="lb-inner"><img alt=""></div>' +
      '<button type="button" class="lb-btn lb-next" aria-label="' + (EN ? "Next" : "التالية") + '">›</button>';
    doc.body.appendChild(dlg);
    var img = $("img", dlg), cur = 0;
    function show(i) {
      cur = (i + items.length) % items.length;
      var src = items[cur];
      img.src = src.getAttribute("href");
      img.alt = ($("img", src) || {}).alt || "";
    }
    items.forEach(function (a, i) {
      a.addEventListener("click", function (e) { e.preventDefault(); show(i); dlg.showModal(); });
    });
    var rtl = root.dir === "rtl";
    $(".lb-close", dlg).addEventListener("click", function () { dlg.close(); });
    $(".lb-prev", dlg).addEventListener("click", function () { show(cur + (rtl ? 1 : -1)); });
    $(".lb-next", dlg).addEventListener("click", function () { show(cur + (rtl ? -1 : 1)); });
    dlg.addEventListener("click", function (e) { if (e.target === dlg || e.target.classList.contains("lb-inner")) dlg.close(); });
    dlg.addEventListener("keydown", function (e) {
      if (e.key === "ArrowLeft") show(cur + (rtl ? 1 : -1));
      if (e.key === "ArrowRight") show(cur + (rtl ? -1 : 1));
    });
  }

  // 6) تصفية الوحدات
  var fbar = $("[data-unit-filter]");
  if (fbar) {
    var rows = $$("[data-unit-card]"), empty = $("[data-units-empty]");
    fbar.addEventListener("click", function (e) {
      var b = e.target.closest(".chip"); if (!b) return;
      $$(".chip", fbar).forEach(function (c) { c.classList.remove("is-on"); c.setAttribute("aria-pressed", "false"); });
      b.classList.add("is-on"); b.setAttribute("aria-pressed", "true");
      var f = b.getAttribute("data-f"), v = b.getAttribute("data-v"), shown = 0;
      rows.forEach(function (r) {
        var ok = f === "all" || (f === "available" && r.getAttribute("data-status") === "available") ||
                 (f === "beds" && r.getAttribute("data-beds") === v);
        r.hidden = !ok; if (ok) shown++;
      });
      if (empty) empty.hidden = shown !== 0;
    });
  }

  // 6b) ترتيب الوحدات
  var sortSel = $("[data-unit-sort]"), grid = $("[data-unit-grid]");
  if (sortSel && grid) {
    sortSel.addEventListener("change", function () {
      var v = sortSel.value, key = "order", dir = 1;
      if (v) { var parts = v.split("-"); key = parts[0]; dir = parts[1] === "desc" ? -1 : 1; }
      var cards = $$("[data-unit-card]", grid);
      cards.sort(function (a, b) {
        var x = +a.getAttribute("data-" + key), y = +b.getAttribute("data-" + key);
        if (x === y) return 0; return (x < y ? -1 : 1) * dir;
      });
      cards.forEach(function (c) { grid.appendChild(c); });
    });
  }

  // 7) حالة التحميل عند إرسال النماذج (تمنع الضغط المزدوج) + إعادة التفعيل عند الرجوع
  $$("form[data-loading-form]").forEach(function (f) {
    f.addEventListener("submit", function () {
      if (f.checkValidity && !f.checkValidity()) return;
      var b = $("button[type=submit]", f);
      if (b) { b.classList.add("is-loading"); b.setAttribute("aria-busy", "true"); }
    });
  });
  window.addEventListener("pageshow", function (e) {
    if (e.persisted) $$(".btn.is-loading").forEach(function (b) { b.classList.remove("is-loading"); b.removeAttribute("aria-busy"); });
  });
  // ===== المرحلة 10 =====
  // 8) شريط تقدم القراءة + زر العودة للأعلى
  var prog = doc.createElement("div");
  prog.className = "scroll-progress"; prog.setAttribute("aria-hidden", "true"); prog.innerHTML = "<span></span>";
  doc.body.appendChild(prog);
  var topBtn = doc.createElement("button");
  topBtn.type = "button"; topBtn.className = "to-top"; topBtn.setAttribute("aria-label", EN ? "Back to top" : "العودة للأعلى");
  topBtn.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
  doc.body.appendChild(topBtn);
  topBtn.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: reduced ? "auto" : "smooth" }); });
  var ticking = false;
  function onProgress() {
    var h = root.scrollHeight - window.innerHeight, p = h > 0 ? Math.min(1, window.scrollY / h) : 0;
    prog.firstChild.style.setProperty("--p", p.toFixed(3)); prog.style.setProperty("--p", p.toFixed(3));
    prog.firstChild.style.transform = "scaleX(" + p.toFixed(3) + ")";
    topBtn.classList.toggle("is-on", window.scrollY > 900); ticking = false;
  }
  window.addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(onProgress); } }, { passive: true });
  onProgress();

  // 9) رسائل التنبيه تختفي تلقائياً (النجاح فقط)
  $$(".flash-success").forEach(function (el) {
    setTimeout(function () { el.classList.add("is-leaving"); setTimeout(function () { el.remove(); }, 400); }, 5500);
  });

  // 10) تبويبات (ARIA) مع التنقل بالأسهم
  $$("[data-tabs]").forEach(function (box) {
    var tabs = $$("[role=tab]", box);
    function select(t, focus) {
      tabs.forEach(function (x) {
        var on = x === t;
        x.setAttribute("aria-selected", on ? "true" : "false"); x.tabIndex = on ? 0 : -1;
        var panel = doc.getElementById(x.getAttribute("aria-controls")); if (panel) panel.hidden = !on;
      });
      if (focus) t.focus();
    }
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { select(t); });
      t.addEventListener("keydown", function (e) {
        var rtlDir = root.dir === "rtl", n = null;
        if (e.key === "ArrowRight") n = i + (rtlDir ? -1 : 1); else if (e.key === "ArrowLeft") n = i + (rtlDir ? 1 : -1);
        else if (e.key === "Home") n = 0; else if (e.key === "End") n = tabs.length - 1;
        if (n !== null) { e.preventDefault(); select(tabs[(n + tabs.length) % tabs.length], true); }
      });
    });
    // إن وُجد خطأ في نموذج تبويب ما، افتحه
    var bad = $(".errorlist", box);
    if (bad) { var pn = bad.closest("[role=tabpanel]"); if (pn) { var tb = $("[aria-controls=" + pn.id + "]", box); if (tb) select(tb); } }
  });

  // 11) لوحة العملاء: سحب وإفلات لتغيير الحالة (الاختيار البديل: صفحة العميل)
  var board = $("[data-board]");
  if (board) {
    var csrf = board.getAttribute("data-csrf"), dragging = null, origin = null;
    function recount() { $$(".board-col", board).forEach(function (c) { var n = $(".board-list", c).children.length; var b = $("[data-col-count]", c); if (b) b.textContent = n; }); }
    board.addEventListener("dragstart", function (e) {
      var card = e.target.closest(".lead-card"); if (!card) return;
      dragging = card; origin = card.parentNode; card.classList.add("is-dragging");
      e.dataTransfer.effectAllowed = "move"; try { e.dataTransfer.setData("text/plain", card.dataset.id); } catch (er) {}
    });
    board.addEventListener("dragend", function () {
      if (dragging) dragging.classList.remove("is-dragging");
      $$(".board-list.is-over", board).forEach(function (z) { z.classList.remove("is-over"); }); dragging = null;
    });
    $$("[data-dropzone]", board).forEach(function (zone) {
      zone.addEventListener("dragover", function (e) { if (!dragging) return; e.preventDefault(); zone.classList.add("is-over"); });
      zone.addEventListener("dragleave", function (e) { if (!zone.contains(e.relatedTarget)) zone.classList.remove("is-over"); });
      zone.addEventListener("drop", function (e) {
        e.preventDefault(); zone.classList.remove("is-over");
        if (!dragging || zone === origin) return;
        var card = dragging, from = origin, status = zone.closest(".board-col").dataset.status;
        zone.insertBefore(card, zone.firstChild); card.classList.add("is-saving"); recount();
        var body = new URLSearchParams(); body.set("status", status); body.set("csrfmiddlewaretoken", csrf);
        var revert = function (msg) { from.insertBefore(card, from.firstChild); card.classList.remove("is-saving"); recount(); if (msg) alert(EN ? "Could not save the change." : "تعذر حفظ التغيير، أعدنا العميل إلى مكانه."); };
        var send = function () {
          fetch(card.dataset.url, { method: "POST", body: body, headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
            .then(function (r) { if (!r.ok) throw new Error("bad"); return r.json(); })
            .then(function () { card.classList.remove("is-saving"); card.classList.add("just-moved"); })
            .catch(function () { revert(true); });
        };
        if (status === "lost" && window.askLost) { window.askLost(function (res) { if (!res) { revert(false); return; } body.set("lost_reason", res.reason); body.set("lost_note", res.note); send(); }); } else { send(); }
      });
    });
  }

  // 12) كلمة المرور: إظهار/إخفاء
  $$("input[type=password]").forEach(function (inp) {
    if (!inp.closest(".auth-card")) return;
    var wrap = doc.createElement("div"); wrap.className = "pw-wrap"; inp.parentNode.insertBefore(wrap, inp); wrap.appendChild(inp);
    var b = doc.createElement("button"); b.type = "button"; b.className = "pw-toggle"; b.textContent = EN ? "Show" : "إظهار";
    b.setAttribute("aria-label", EN ? "Show password" : "إظهار كلمة المرور");
    b.addEventListener("click", function () { var show = inp.type === "password"; inp.type = show ? "text" : "password"; b.textContent = show ? (EN ? "Hide" : "إخفاء") : (EN ? "Show" : "إظهار"); });
    wrap.appendChild(b);
  });

  // 13) المشاركة / نسخ الرابط
  $$("[data-copy-link]").forEach(function (b) {
    b.addEventListener("click", function () {
      var done = function () { var t = b.textContent; b.textContent = EN ? "Copied" : "تم النسخ"; setTimeout(function () { b.textContent = t; }, 1800); };
      if (navigator.clipboard) navigator.clipboard.writeText(location.href).then(done); else done();
    });
  });

  // 14) المقارنة: تمييز أفضل قيمة في كل صف
  $$("tr[data-best]").forEach(function (tr) {
    var cells = $$("td[data-val]", tr).filter(function (td) { return td.dataset.val !== "" && !isNaN(parseFloat(td.dataset.val)); });
    if (cells.length < 2) return;
    var vals = cells.map(function (td) { return parseFloat(td.dataset.val); });
    var best = tr.dataset.best === "min" ? Math.min.apply(null, vals) : Math.max.apply(null, vals);
    if (vals.every(function (v) { return v === best; })) return;
    cells.forEach(function (td) { if (parseFloat(td.dataset.val) === best) td.classList.add("is-best"); });
  });

  // 15) صفحة الشكر: احتفال خفيف
  var thanks = $(".thanks-icon");
  if (thanks && !reduced) {
    var cf = doc.createElement("div"); cf.className = "confetti"; cf.setAttribute("aria-hidden", "true");
    var cols = ["#c9a24b", "#0d2440", "#22c55e", "#f59e0b", "#3b82f6"];
    for (var i = 0; i < 36; i++) {
      var p = doc.createElement("i"); p.style.left = (Math.random() * 100) + "%"; p.style.background = cols[i % cols.length];
      p.style.animationDuration = (2.2 + Math.random() * 2) + "s"; p.style.animationDelay = (Math.random() * .6) + "s"; cf.appendChild(p);
    }
    doc.body.appendChild(cf); setTimeout(function () { cf.remove(); }, 5200);
  }

  // 16) حاسبات: تمرير سلس للتبويب المختار وتمييزه
  var ctabs = $$(".calc-tabs a");
  if (ctabs.length && "IntersectionObserver" in window) {
    var cio = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) ctabs.forEach(function (a) { a.classList.toggle("is-on", a.getAttribute("href") === "#" + e.target.id); }); });
    }, { rootMargin: "-30% 0px -55% 0px" });
    $$(".calc-card[id]").forEach(function (c) { cio.observe(c); });
  }
  // 17) إظهار أي نموذج GET بنتيجة: التمرير للنتيجة
  var res = $(".calc-result");
  if (res) { var host = res.closest(".calc-card"); if (host) setTimeout(function () { host.scrollIntoView({ block: "center", behavior: reduced ? "auto" : "smooth" }); }, 150); }

  // 18) إرسال نموذج بالطلبات الخاصة بالمهام: إزالة الصف بسلاسة
  $$("[data-done-form]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var card = f.closest("[data-task]");
      fetch(f.action, { method: "POST", body: new FormData(f), headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
        .then(function (r) { if (!r.ok) throw new Error("bad"); if (card) { card.classList.add("is-leaving"); setTimeout(function () { card.remove(); }, 320); } })
        .catch(function () { f.submit(); });
    });
  });
})();

/* المرحلة 11 */
(function () {
  var doc = document, EN = doc.documentElement.lang === "en";
  function $(s, r) { return (r || doc).querySelector(s); } function $$(s, r) { return Array.prototype.slice.call((r || doc).querySelectorAll(s)); }
  // شريط الفريق: اجعل التبويب الحالي ظاهراً
  var cur = $(".staff-nav a[aria-current=page]"); if (cur && cur.scrollIntoView) { var nav = cur.parentNode; var off = cur.offsetLeft - (nav.clientWidth - cur.offsetWidth) / 2; if (nav.scrollTo) nav.scrollTo({ left: off }); }
  // الأسئلة الشائعة: بحث فوري
  var q = $("[data-faq-filter]");
  if (q) {
    var items = $$(".faq-item"), empty = $("[data-faq-empty]");
    q.addEventListener("input", function () {
      var v = q.value.trim().toLowerCase(), n = 0;
      items.forEach(function (it) { var m = !v || it.textContent.toLowerCase().indexOf(v) > -1; it.hidden = !m; if (m) n++; if (v && m) it.open = true; });
      if (empty) empty.hidden = n > 0;
    });
  }
  // لوحة العملاء: نقل عبر القائمة (يعمل باللمس ولوحة المفاتيح)
  var board = $("[data-board]");
  if (board) {
    var csrf = board.getAttribute("data-csrf");
    board.addEventListener("change", function (e) {
      var sel = e.target.closest && e.target.closest("[data-move]"); if (!sel) return;
      var card = sel.closest(".lead-card"), from = card.parentNode;
      var col = $$(".board-col", board).filter(function (c) { return c.dataset.status === sel.value; })[0]; if (!col) return;
      var zone = $(".board-list", col); if (zone === from) return;
      var prev = from.closest(".board-col").dataset.status;
      zone.insertBefore(card, zone.firstChild); card.classList.add("is-saving");
      $$(".board-col", board).forEach(function (c) { var b = $("[data-col-count]", c); if (b) b.textContent = $(".board-list", c).children.length; });
      var body = new URLSearchParams(); body.set("status", sel.value); body.set("csrfmiddlewaretoken", csrf);
      var recount2 = function () { $$(".board-col", board).forEach(function (c) { var b = $("[data-col-count]", c); if (b) b.textContent = $(".board-list", c).children.length; }); };
      var revert = function (msg) { from.insertBefore(card, from.firstChild); sel.value = prev; card.classList.remove("is-saving"); recount2(); if (msg) alert(EN ? "Could not save the change." : "تعذر حفظ التغيير، أعدنا العميل إلى مكانه."); };
      var send = function () {
        fetch(card.dataset.url, { method: "POST", body: body, headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
          .then(function (r) { if (!r.ok) throw new Error("bad"); return r.json(); })
          .then(function () { card.classList.remove("is-saving"); card.classList.add("just-moved"); })
          .catch(function () { revert(true); });
      };
      if (sel.value === "lost" && window.askLost) { window.askLost(function (res) { if (!res) { revert(false); return; } body.set("lost_reason", res.reason); body.set("lost_note", res.note); send(); }); } else { send(); }
    });
    // مزامنة القائمة بعد السحب
    board.addEventListener("dragend", function () { setTimeout(function () { $$(".lead-card", board).forEach(function (c) { var s = $("[data-move]", c); if (s) s.value = c.closest(".board-col").dataset.status; }); }, 50); });
  }

  // زر طباعة عام: أي عنصر عليه data-print يفتح حوار الطباعة
  doc.addEventListener("click", function (e) {
    var p = e.target.closest && e.target.closest("[data-print]");
    if (p) { e.preventDefault(); window.print(); }
  });
})();

