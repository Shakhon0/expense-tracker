// Amount inputs (digits only) and refresh(): reloads every screen after a change.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Amount fields: digits only, no pasting ---------- */
// Every amount field has inputmode="decimal". Only typed digits and one comma get in:
// pasting / dropping text or keyboard suggestions are blocked, anything else is cleaned out.
const AMOUNT_SEL = 'input[inputmode="decimal"]';
function cleanAmount(v, signed) {
  v = String(v).replace(/[\s\u00a0]/g, "").replace(/\./g, ",");
  const neg = signed && v.startsWith("-");
  v = v.replace(/[^0-9,]/g, "");
  const i = v.indexOf(",");
  let whole = i < 0 ? v : v.slice(0, i), frac = i < 0 ? null : v.slice(i + 1).replace(/,/g, "").slice(0, 2);
  whole = whole.replace(/^0+(?=\d)/, "").slice(0, 10);
  if (frac !== null && !whole) whole = "0";
  return (neg ? "-" : "") + whole + (frac !== null ? "," + frac : "");
}
let pasteHintShown = 0;
function blockPaste(e) {
  if (!e.target.matches?.(AMOUNT_SEL)) return;
  e.preventDefault();
  if (Date.now() - pasteHintShown > 4000) { pasteHintShown = Date.now(); toast(T("В поле суммы можно только набирать цифры")); }
}
document.addEventListener("paste", blockPaste, true);
document.addEventListener("drop", blockPaste, true);
document.addEventListener("beforeinput", (e) => {
  if (!e.target.matches?.(AMOUNT_SEL)) return;
  if (["insertFromPaste", "insertFromPasteAsQuotation", "insertFromDrop", "insertFromYank", "insertReplacementText"].includes(e.inputType)) {
    e.preventDefault();
    return;
  }
  if (e.inputType === "insertText" && e.data && !/^[0-9.,\-]+$/.test(e.data)) e.preventDefault();
}, true);
document.addEventListener("input", (e) => {
  const el = e.target;
  if (!el.matches?.(AMOUNT_SEL)) return;
  const clean = cleanAmount(el.value, el.hasAttribute("data-signed"));
  if (clean !== el.value) el.value = clean;
}, true);

/* ---------- Wiring ---------- */
function refresh() {
  state.notesLoaded = false;
  return Promise.all([loadHero(), loadTrend(), loadList(), loadBudgets(), loadRules(), loadQuick(), loadAccounts(), loadGoals(), $("calDialog").open ? loadCalendar() : null])
    .then(loadOnboarding)
    .catch((e) => toast(e.message, true));
}
