(function () {
  function apply(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("aqarat-theme", theme); } catch (e) {}
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("#theme-toggle");
    if (!b) return;
    var cur = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
    apply(cur === "dark" ? "light" : "dark");
  });
})();
