/* المرحلة 14: حوار سبب الخسارة + القوالب الجاهزة */
(function () {
  var doc = document;
  function $(s, r) { return (r || doc).querySelector(s); }
  var dlg = $("#lost-dialog");
  var pending = null;
  function finish(res) { var cb = pending; pending = null; if (dlg.open) dlg.close(); if (cb) cb(res); }
  if (dlg) {
    var form = $("[data-lost-form]", dlg), reason = $("#lost-reason", dlg), note = $("#lost-note", dlg);
    window.askLost = function (cb) {
      pending = cb; reason.value = ""; note.value = "";
      if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
      reason.focus();
    };
    form.addEventListener("submit", function (e) { e.preventDefault(); if (!reason.value) { reason.focus(); return; } finish({ reason: reason.value, note: note.value }); });
    $("[data-lost-cancel]", dlg).addEventListener("click", function () { finish(null); });
    dlg.addEventListener("cancel", function (e) { e.preventDefault(); finish(null); });
  }
  var post = $("[data-lost-post]"), openBtn = $("[data-lost-open]");
  if (post && openBtn && window.askLost) {
    openBtn.addEventListener("click", function () {
      window.askLost(function (res) { if (!res) return; post.elements.lost_reason.value = res.reason; post.elements.lost_note.value = res.note; post.submit(); });
    });
  }
  // القوالب
  var panel = $("[data-msg-panel]");
  if (panel) {
    var sel = $("[data-msg-select]", panel), txt = $("[data-msg-text]", panel), wa = $("[data-msg-wa]", panel), cp = $("[data-msg-copy]", panel), st = $("[data-msg-status]", panel);
    function sync() { var on = txt.value.trim().length > 0; wa.disabled = !on; cp.disabled = !on; }
    function log(channel) {
      if (!sel.value) return;
      var b = new URLSearchParams(); b.set("template", sel.value); b.set("channel", channel); b.set("csrfmiddlewaretoken", panel.dataset.csrf);
      fetch(panel.dataset.usedUrl, { method: "POST", body: b, headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" });
    }
    sel.addEventListener("change", function () { var o = sel.options[sel.selectedIndex]; txt.value = o && o.dataset.text ? o.dataset.text : ""; st.textContent = ""; sync(); });
    txt.addEventListener("input", sync);
    wa.addEventListener("click", function () {
      window.open("https://wa.me/" + panel.dataset.wa + "?text=" + encodeURIComponent(txt.value), "_blank", "noopener");
      log("whatsapp"); st.textContent = "فُتح واتساب بالنص الجاهز.";
    });
    cp.addEventListener("click", function () {
      var done = function () { st.textContent = "تم نسخ النص."; log("copy"); };
      if (navigator.clipboard) navigator.clipboard.writeText(txt.value).then(done, function () { txt.select(); st.textContent = "حدد النص وانسخه يدوياً."; });
      else { txt.select(); st.textContent = "حدد النص وانسخه يدوياً."; }
    });
  }
  // مواعيد متابعة جاهزة: زر واحد يعبّئ حقل الموعد (توقيت الجهاز المحلي، 9 صباحاً)
  var fuInput = doc.getElementById("id_fu-due_at");
  if (fuInput) {
    var pad = function (n) { return (n < 10 ? "0" : "") + n; };
    doc.addEventListener("click", function (e) {
      var btn = e.target.closest && e.target.closest("[data-fu-preset]");
      if (!btn) return;
      var d = new Date();
      d.setDate(d.getDate() + parseInt(btn.getAttribute("data-fu-preset"), 10));
      d.setHours(9, 0, 0, 0);
      fuInput.value = d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes());
      fuInput.focus();
    });
  }
  // وحدات مناسبة: تسجيل الإرسال/النسخ في السجل (لا إرسال تلقائي)
  var mbox = $("[data-match-box]");
  if (mbox) {
    var mst = $("[data-match-status]", mbox);
    function mlog(row, channel) {
      var b = new URLSearchParams(); b.set("unit", row.dataset.unit); b.set("channel", channel); b.set("csrfmiddlewaretoken", mbox.dataset.csrf);
      fetch(mbox.dataset.sentUrl, { method: "POST", body: b, headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
        .then(function () { row.classList.add("is-sent"); mst.textContent = "سُجّل في السجل الزمني. لن تُقترح هذه الوحدة لهذا العميل مرة أخرى."; });
    }
    mbox.addEventListener("click", function (e) {
      var row = e.target.closest("[data-unit]"); if (!row) return;
      if (e.target.closest("[data-match-wa]")) mlog(row, "whatsapp");
      var c = e.target.closest("[data-match-copy]");
      if (c) {
        var done = function () { mst.textContent = "تم نسخ رابط الوحدة."; mlog(row, "copy"); };
        if (navigator.clipboard) navigator.clipboard.writeText(c.dataset.url).then(done, function () { mst.textContent = c.dataset.url; });
        else mst.textContent = c.dataset.url;
      }
    });
  }
})();
