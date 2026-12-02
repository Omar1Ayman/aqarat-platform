// خريطة كل المشاريع: علامات تفتح نافذة باسم المشروع ورابطه (Leaflet + OSM).
(function () {
  "use strict";
  var mapEl = document.getElementById("projects-map");
  if (!mapEl) return;
  function init() {
    if (typeof L === "undefined") { setTimeout(init, 150); return; }
    var data = [];
    var dataEl = document.getElementById("projects-map-data");
    if (dataEl) {
      try { data = JSON.parse(dataEl.textContent); } catch (e) { data = []; }
    }
    if (!data.length) return;
    var map = L.map(mapEl);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors"
    }).addTo(map);
    var bounds = [], markers = [], side = document.getElementById("map-side"), items = [];
    data.forEach(function (p, idx) {
      var div = document.createElement("div");
      var a = document.createElement("a");
      a.href = p.url;
      a.textContent = p.name;
      div.appendChild(a);
      div.appendChild(document.createElement("br"));
      div.appendChild(document.createTextNode(p.district + " - " + p.status));
      if (p.starting_price) {
        div.appendChild(document.createElement("br"));
        div.appendChild(document.createTextNode(Number(p.starting_price).toLocaleString() + " SAR"));
      }
      var mk = L.marker([p.lat, p.lon]).addTo(map).bindPopup(div);
      markers.push(mk);
      bounds.push([p.lat, p.lon]);
      if (side) {
        var btn = document.createElement("button");
        btn.type = "button"; btn.className = "card map-item"; btn.setAttribute("role", "listitem");
        var th = document.createElement("span"); th.className = "mi-thumb"; th.setAttribute("aria-hidden", "true");
        var tx = document.createElement("span");
        var st = document.createElement("strong"); st.textContent = p.name;
        var sm = document.createElement("small"); sm.textContent = p.district + " - " + p.status;
        tx.appendChild(st); tx.appendChild(sm);
        if (p.starting_price) { var pr = document.createElement("small"); pr.style.display = "block"; pr.textContent = Number(p.starting_price).toLocaleString("en-US") + " SAR"; tx.appendChild(pr); }
        btn.appendChild(th); btn.appendChild(tx);
        btn.addEventListener("click", function () {
          items.forEach(function (i) { i.classList.remove("is-active"); }); btn.classList.add("is-active");
          map.flyTo([p.lat, p.lon], 15, { duration: .8 }); mk.openPopup();
        });
        side.appendChild(btn); items.push(btn);
      }
    });
    map.fitBounds(bounds, { padding: [30, 30], maxZoom: 13 });
  }
  init();
})();
