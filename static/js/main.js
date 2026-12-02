(function () {
  "use strict";

  // حاسبة التمويل العقاري (قسط شهري بهامش ربح ثابت)
  var priceEl = document.getElementById("calc-price");
  if (priceEl) {
    var fmt = new Intl.NumberFormat("ar-SA", { maximumFractionDigits: 0 });
    var calc = function () {
      var price = parseFloat(priceEl.value) || 0;
      var downPct = parseFloat(document.getElementById("calc-down").value) || 0;
      var annualRate = parseFloat(document.getElementById("calc-rate").value) || 0;
      var years = parseInt(document.getElementById("calc-years").value, 10) || 0;

      var downPay = price * (downPct / 100);
      var principal = price - downPay;
      var monthly = 0;
      if (principal > 0 && years > 0) {
        var n = years * 12;
        var r = annualRate / 100 / 12;
        monthly = r > 0 ? (principal * r * Math.pow(1 + r, n)) / (Math.pow(1 + r, n) - 1) : principal / n;
      }
      document.getElementById("calc-monthly").textContent = fmt.format(Math.round(monthly)) + " ر.س";
      document.getElementById("calc-amount").textContent = fmt.format(Math.round(principal)) + " ر.س";
      document.getElementById("calc-downpay").textContent = fmt.format(Math.round(downPay)) + " ر.س";
    };
    ["calc-price", "calc-down", "calc-rate", "calc-years"].forEach(function (id) {
      document.getElementById(id).addEventListener("input", calc);
    });
    calc();
  }
})();

// خانات المعاينة: تعبئة الساعات المتاحة فعلياً عند اختيار اليوم
document.querySelectorAll("form[data-project]").forEach(function (form) {
  var dateInput = form.querySelector(".slot-date");
  var slotSelect = form.querySelector(".slot-time");
  if (!dateInput || !slotSelect) return;
  dateInput.addEventListener("change", function () {
    slotSelect.innerHTML = '<option value="">...جاري التحميل</option>';
    slotSelect.classList.add("slot-loading");
    if (!dateInput.value) return;
    fetch("/leads/api/slots/?project=" + encodeURIComponent(form.getAttribute("data-project")) +
          "&date=" + encodeURIComponent(dateInput.value))
      .then(function (r) { return r.json(); })
      .then(function (data) {
        slotSelect.classList.remove("slot-loading");
        slotSelect.innerHTML = '<option value="">اختر الساعة (اختياري)</option>';
        (data.slots || []).forEach(function (s) {
          var opt = document.createElement("option");
          opt.value = s;
          opt.textContent = s;
          slotSelect.appendChild(opt);
        });
        if (!data.slots || !data.slots.length) {
          slotSelect.innerHTML = '<option value="">لا خانات متاحة هذا اليوم</option>';
        }
      })
      .catch(function () {
        slotSelect.classList.remove("slot-loading");
        slotSelect.innerHTML = '<option value="">تعذر تحميل الخانات</option>';
      });
  });
});

// الخريطة التفاعلية: موقع المشروع والأماكن القريبة (Leaflet + OpenStreetMap)
(function () {
  var mapEl = document.getElementById("project-map");
  if (!mapEl) return;
  function popupText(text) {
    var content = document.createElement("span");
    content.textContent = text;
    return content;
  }
  function initMap() {
    if (typeof L === "undefined") { setTimeout(initMap, 150); return; }
    var lat = parseFloat(mapEl.getAttribute("data-lat"));
    var lon = parseFloat(mapEl.getAttribute("data-lon"));
    var map = L.map(mapEl).setView([lat, lon], 14);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);
    L.marker([lat, lon]).addTo(map)
      .bindPopup(popupText(mapEl.getAttribute("data-name") || "")).openPopup();
    var placesEl = document.getElementById("nearby-places-data");
    if (placesEl) {
      try {
        JSON.parse(placesEl.textContent).forEach(function (p) {
          L.circleMarker([p.lat, p.lon], { radius: 7 }).addTo(map)
            .bindPopup(popupText(p.name + " (" + p.category + ")"));
        });
      } catch (e) { /* بيانات الأماكن اختيارية */ }
    }
  }
  initMap();
})();

// قائمة الموبايل: فتح/إغلاق بدون أي معالجات inline (متوافق مع CSP)
(function () {
  var navToggle = document.getElementById("nav-toggle");
  if (!navToggle) return;
  navToggle.addEventListener("click", function () {
    var open = document.body.classList.toggle("nav-open");
    navToggle.setAttribute("aria-expanded", open ? "true" : "false");
  });
  window.addEventListener("pageshow", function () {
    document.body.classList.remove("nav-open");
    navToggle.setAttribute("aria-expanded", "false");
  });
})();
