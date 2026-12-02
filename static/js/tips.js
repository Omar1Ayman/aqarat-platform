/* تلميحات قابلة للإغلاق: تُحفظ في المتصفح بالمعرّف، وزر «أعد إظهار التلميحات». */
(function () {
  var KEY = "aqarat-tips-dismissed", all = [].slice.call(document.querySelectorAll(".tip[data-tip-id]"));
  var seen = {}; try { seen = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
  all.forEach(function (t) {
    if (seen[t.getAttribute("data-tip-id")]) { t.hidden = true; return; }
    var b = t.querySelector(".tip-x");
    if (b) b.addEventListener("click", function () {
      t.hidden = true; seen[t.getAttribute("data-tip-id")] = 1;
      try { localStorage.setItem(KEY, JSON.stringify(seen)); } catch (e) {}
    });
  });
  var r = document.getElementById("tips-reset");
  if (r) r.addEventListener("click", function () { try { localStorage.removeItem(KEY); } catch (e) {} all.forEach(function (t) { t.hidden = false; }); });
})();
