// Small controls: the filter popover, "?" help buttons, light / dark theme.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Filter popover (income / expense / category) ---------- */
function updateFilterBadge() {
  const n = ($("fType").value ? 1 : 0) + ($("fCat").value ? 1 : 0) + ($("fAcc").value ? 1 : 0);
  $("filterBadge").hidden = !n; $("filterBadge").textContent = n;
}
function setFilterType(v) {
  $("fType").value = v;
  $("fTypeSeg").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.ftype === v));
  updateFilterBadge(); loadList();
}
$("filterBtn").onclick = (e) => {
  e.stopPropagation();
  const pop = $("filterPop"); pop.hidden = !pop.hidden;
  $("filterBtn").setAttribute("aria-expanded", String(!pop.hidden));
};
$("fTypeSeg").onclick = (e) => { const b = e.target.closest("[data-ftype]"); if (b) setFilterType(b.dataset.ftype); };
$("filterReset").onclick = () => { $("fCat").value = ""; $("fAcc").value = ""; setFilterType(""); };
document.addEventListener("click", (e) => {
  if (!e.target.closest(".filter-wrap")) { $("filterPop").hidden = true; $("filterBtn").setAttribute("aria-expanded", "false"); }
});

/* ---------- "?" help buttons ---------- */
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-help]"); if (!b) return;
  const box = $("help-" + b.dataset.help), open = box.hidden;
  box.hidden = !open; b.setAttribute("aria-expanded", String(open));
});

/* ---------- Theme ---------- */
const ICON_MOON = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>`;
const ICON_SUN = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>`;
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  $("themeBtn").innerHTML = t === "dark" ? ICON_SUN : ICON_MOON;
  $("themeBtn").setAttribute("aria-label", t === "dark" ? T("Включить светлую тему") : T("Включить тёмную тему"));
  document.querySelector('meta[name="theme-color"]').setAttribute("content", t === "dark" ? "#0E121B" : "#1B2130");
}
$("themeBtn").onclick = () => {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  store.set("md_theme", t); applyTheme(t);
};
applyTheme(document.documentElement.dataset.theme || "light");
