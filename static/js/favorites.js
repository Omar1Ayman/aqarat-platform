// المفضلة: حفظ اختيارات الزائر في متصفحه (localStorage) بلا حسابات ولا تتبع.
(function () {
  "use strict";
  var KEY = "aqarat-favorites";
  var EN = document.documentElement.lang === "en";

  function read() {
    try {
      var d = JSON.parse(localStorage.getItem(KEY) || "{}");
      return {
        projects: Array.isArray(d.projects) ? d.projects : [],
        units: Array.isArray(d.units) ? d.units : []
      };
    } catch (e) {
      return { projects: [], units: [] };
    }
  }
  function write(d) {
    try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) {}
  }
  function listFor(type) { return type === "unit" ? "units" : "projects"; }
  function has(type, id) { return read()[listFor(type)].indexOf(id) !== -1; }
  function toggle(type, id) {
    var d = read();
    var list = d[listFor(type)];
    var i = list.indexOf(id);
    if (i === -1) { list.push(id); } else { list.splice(i, 1); }
    write(d);
  }
  function paint(btn) {
    var on = has(btn.getAttribute("data-fav-type"), btn.getAttribute("data-fav-id"));
    btn.classList.toggle("fav-on", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    btn.title = on ? (EN ? "Remove from favorites" : "إزالة من المفضلة")
                     : (EN ? "Add to favorites" : "أضف للمفضلة");
  }
  function paintAll() {
    var btns = document.querySelectorAll(".fav-btn");
    for (var i = 0; i < btns.length; i++) paint(btns[i]);
    var c = document.getElementById("fav-count");
    if (c) {
      var d = read(), n = d.projects.length + d.units.length;
      c.textContent = n; c.hidden = n === 0;
    }
  }
  var HEART = '<svg class="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20s-8-4.6-8-10.2A4.6 4.6 0 0 1 12 7a4.6 4.6 0 0 1 8 2.8C20 15.4 12 20 12 20z"/></svg>';

  var fmt = new Intl.NumberFormat(EN ? "en-US" : "ar-SA", { maximumFractionDigits: 0 });
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function favButton(type, id) {
    var b = el("button", "fav-btn");
    b.type = "button";
    b.setAttribute("data-fav-type", type);
    b.setAttribute("data-fav-id", id);
    b.innerHTML = HEART;
    return b;
  }

  function renderFavorites(data) {
    var projBox = document.getElementById("fav-projects");
    var unitBox = document.getElementById("fav-units");
    var emptyBox = document.getElementById("fav-empty");
    var any = data.projects.length + data.units.length > 0;
    emptyBox.hidden = any;
    document.getElementById("fav-projects-head").hidden = !data.projects.length;
    document.getElementById("fav-units-head").hidden = !data.units.length;

    projBox.innerHTML = "";
    data.projects.forEach(function (p) {
      var card = el("article", "card project-card is-in");
      var media = el("a", "pc-media");
      media.href = p.url; media.tabIndex = -1; media.setAttribute("aria-hidden", "true");
      if (p.cover) { var im = el("img", "pc-img"); im.src = p.cover; im.alt = ""; im.loading = "lazy"; media.appendChild(im); }
      media.appendChild(el("span", "badge badge-" + p.status_code + " pc-status", p.status));
      card.appendChild(media);
      card.appendChild(favButton("project", p.slug));
      var body = el("div", "card-body");
      body.appendChild(el("p", "pc-loc", p.district + " · " + p.city));
      var h = el("h3");
      var a = el("a", null, p.name);
      a.href = p.url;
      h.appendChild(a);
      body.appendChild(h);
      if (p.starting_price) {
        var foot = el("div", "pc-foot");
        var pr = el("p", "price");
        pr.appendChild(el("small", null, (EN ? "From " : "تبدأ من ") ));
        pr.appendChild(el("strong", null, fmt.format(p.starting_price)));
        pr.appendChild(el("small", null, (EN ? " SAR" : " ر.س")));
        foot.appendChild(pr); body.appendChild(foot);
      }
      card.appendChild(body);
      projBox.appendChild(card);
    });

    unitBox.innerHTML = "";
    data.units.forEach(function (u) {
      var card = el("article", "card project-card is-in");
      var body = el("div", "card-body");
      body.appendChild(el("span", "badge badge-unit-" + u.status_code, u.status));
      var h = el("h3");
      var a = el("a", null, u.type + " " + u.unit_number);
      a.href = u.project_url;
      h.appendChild(a);
      body.appendChild(h);
      body.appendChild(el("p", "muted", u.project_name));
      body.appendChild(el("p", null,
        u.bedrooms + (EN ? " bed · " : " غرف · ") + u.area_sqm + " م²"));
      body.appendChild(el("p", "price", fmt.format(u.price) + (EN ? " SAR" : " ر.س")));
      body.appendChild(favButton("unit", String(u.id)));
      card.appendChild(body);
      unitBox.appendChild(card);
    });
    paintAll();
  }

  function loadFavorites() {
    var d = read();
    var emptyBox = document.getElementById("fav-empty");
    if (!d.projects.length && !d.units.length) {
      document.getElementById("fav-projects").innerHTML = "";
      document.getElementById("fav-units").innerHTML = "";
      document.getElementById("fav-projects-head").hidden = true;
      document.getElementById("fav-units-head").hidden = true;
      emptyBox.hidden = false;
      return;
    }
    var sk = document.getElementById("fav-loading"); if (sk) sk.hidden = false;
    fetch("/api/favorites/?projects=" + encodeURIComponent(d.projects.join(",")) +
          "&units=" + encodeURIComponent(d.units.join(",")))
      .then(function (r) { return r.json(); })
      .then(function (data) { if (sk) sk.hidden = true; renderFavorites(data); })
      .catch(function () { if (sk) sk.hidden = true; emptyBox.hidden = false; });
  }

  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest(".fav-btn");
    if (!btn) return;
    e.preventDefault();
    toggle(btn.getAttribute("data-fav-type"), btn.getAttribute("data-fav-id"));
    paintAll();
    btn.classList.remove("fav-pop"); void btn.offsetWidth; btn.classList.add("fav-pop");
    if (document.getElementById("favorites-app")) loadFavorites();
  });
  document.addEventListener("DOMContentLoaded", function () {
    paintAll();
    if (document.getElementById("favorites-app")) loadFavorites();
  });
})();
