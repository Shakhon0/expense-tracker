// Runs before the page paints: applies the saved (or system) theme so there is no white flash.
(function () {
  var t = null; try { t = localStorage.getItem("md_theme"); } catch (e) {}
  if (!t) t = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  document.documentElement.dataset.theme = t;
})();
