// عدّاد العرض المؤقت: يقرأ تاريخ الانتهاء من data-offer-ends ويخفي البانر عند انتهائه.
(function () {
  "use strict";
  var banner = document.querySelector("[data-offer-ends]");
  if (!banner) return;
  var ends = Date.parse(banner.getAttribute("data-offer-ends"));
  if (isNaN(ends)) return;
  function tick() {
    var left = Math.max(0, Math.floor((ends - Date.now()) / 1000));
    var values = {
      d: Math.floor(left / 86400),
      h: Math.floor((left % 86400) / 3600),
      m: Math.floor((left % 3600) / 60),
      s: left % 60
    };
    var nodes = banner.querySelectorAll("[data-cd]");
    for (var i = 0; i < nodes.length; i++) {
      var k = nodes[i].getAttribute("data-cd");
      nodes[i].textContent = values[k];
    }
    if (left <= 0) {
      banner.style.display = "none";
      clearInterval(timer);
    }
  }
  var timer = setInterval(tick, 1000);
  tick();
})();
