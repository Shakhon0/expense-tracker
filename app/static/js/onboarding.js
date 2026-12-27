// First steps card on the home screen: only until the first operation is added, then it goes away.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- First steps (new users) ---------- */
const onb = { hidden: store.get("md_onboard_hide") === "1", hasTx: false, hasKey: false };
async function loadOnboarding() {
  if (onb.hidden) return renderOnboarding();
  try {
    const [txs, keys] = await Promise.all([api("/transactions?limit=1"), api("/api-keys")]);
    onb.hasTx = txs.total > 0; onb.hasKey = keys.length > 0;
  } catch {}
  renderOnboarding();
}
function onboardingSteps() {
  const steps = [
    { done: onb.hasTx, text: T("Добавьте первую трату или доход"), act: T("Добавить"), go: () => openTx() },
    { done: state.budgets.length > 0, text: T("Задайте месячный лимит на категорию"), act: T("К бюджетам"), go: () => showTab("budgets") },
    { done: onb.hasKey, text: T("Пусть оплаты телефоном записываются сами"), act: T("Настроить"), go: () => $("autoBtn").click() },
  ];
  if (push.supported || isIOS) steps.push({ done: push.on === true, text: T("Включите уведомления о лимитах"), act: T("Включить"), go: openNotify });
  return steps;
}
function renderOnboarding() {
  const box = $("onboard"), steps = onboardingSteps(), done = steps.filter((s) => s.done).length;
  if (onb.hidden || onb.hasTx || done === steps.length) { box.hidden = true; box.innerHTML = ""; return; }
  box.hidden = false;
  box.innerHTML = `<div class="onb-head"><h3>${T("Первые шаги")}</h3><span class="onb-count">${T("{0} из {1}", done, steps.length)}</span>
      <button class="link-btn" data-onb-hide>${T("Скрыть")}</button></div>
    <ol class="onb-list">${steps.map((s, i) => `<li class="${s.done ? "done" : ""}">
      <span class="onb-mark" aria-hidden="true">${s.done ? "✓" : i + 1}</span>
      <span class="onb-text">${s.text}${s.done ? `<span class="sr-only"> — ${T("готово")}</span>` : ""}</span>
      ${s.done ? "" : `<button class="btn btn-ghost" data-onb="${i}">${s.act}</button>`}</li>`).join("")}</ol>`;
}
$("onboard").addEventListener("click", (e) => {
  if (e.target.closest("[data-onb-hide]")) { onb.hidden = true; store.set("md_onboard_hide", "1"); renderOnboarding(); return; }
  const b = e.target.closest("[data-onb]"); if (b) onboardingSteps()[Number(b.dataset.onb)].go();
});
const MORE_SCREENS = ["more", "recurring", "cats", "ask"];
function showTab(name) {
  const navName = MORE_SCREENS.includes(name) ? "more" : name;
  document.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", t.dataset.tab === navName));
  document.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== "panel-" + name));
  $("app").dataset.screen = name;
  window.scrollTo({ top: 0 });
}
document.addEventListener("click", (e) => { const b = e.target.closest("[data-back]"); if (b) showTab(b.dataset.back); });
$("panel-more").addEventListener("click", (e) => {
  const b = e.target.closest("[data-more]"); if (!b) return;
  const act = b.dataset.more;
  if (act === "recurring" || act === "cats") return showTab(act);
  if (act === "ask") return openAsk();
  if (act === "lang") return $("langDialog").showModal();
  if (act === "notify") return openNotify();
  if (act === "fast") return openFast();
  const target = { base: "baseCurBtn", auto: "autoBtn", data: "dataBtn", pw: "changePwBtn", logout: "logoutBtn", delete: "deleteAccBtn", theme: "themeBtn" }[act];
  if (target) $(target).click();
  if (act === "theme") updateMoreLabels();
});
function updateMoreLabels() {
  $("moreBase").textContent = `${curName(state.base)}, ${CUR[state.base]}`;
  $("moreLang").textContent = LANGS[LANG].name;
  $("moreTheme").textContent = document.documentElement.dataset.theme === "dark" ? T("Тёмная") : T("Светлая");
  $("moreEmail").textContent = isDemo() ? T("Демо") : store.get(EMAIL_KEY) || "";
}
$("qaIncome").onclick = () => { openTx(); setTxType("income"); };
$("qaTransfer").onclick = () => { if (!state.accounts.length) return; openTransfer(); };
$("qaCal").onclick = () => $("openCal").click();
$("alerts").addEventListener("click", (e) => { const b = e.target.closest("[data-goto]"); if (b) showTab(b.dataset.goto); });
$("addRule").onclick = () => openRule();
$("txDay").innerHTML = Array.from({ length: 31 }, (_, i) => `<option value="${i + 1}">${T("{0}-го числа{1}", i + 1, i + 1 >= 29 ? T(" (или последний день месяца)") : "")}</option>`).join("");
$("txDate").addEventListener("change", () => {
  const d = $("txDate").value ? new Date($("txDate").value + "T00:00:00").getDate() : null;
  $("repeatHint").textContent = d ? `${T("Добавится само каждый следующий месяц {0}", dayWord(d))}` : T("Добавится само в этот же день следующих месяцев");
});

$("prevMonth").onclick = () => { if (--state.month < 1) { state.month = 12; state.year--; } refresh(); };
$("nextMonth").onclick = () => { if (++state.month > 12) { state.month = 1; state.year++; } refresh(); };
$("addBtn").onclick = () => openTx();

document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => showTab(tab.dataset.tab)));

$("periodSeg").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  state.period = b.dataset.period;
  $("periodSeg").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
  $("rangeBox").classList.toggle("on", state.period === "range");
  loadList();
});
let searchTimer;
$("fSearch").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => loadList(), 300); });
["fCat", "fAcc", "dateFrom", "dateTo"].forEach((id) => $(id).addEventListener("change", () => { updateFilterBadge(); loadList(); }));
