// Recurring payments: rent, subscriptions, salary that add themselves every month.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Recurring ---------- */
const ICON_PAUSE = `<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><rect x="3" y="2" width="3" height="10" rx="1" fill="currentColor"/><rect x="8" y="2" width="3" height="10" rx="1" fill="currentColor"/></svg>`;
const ICON_PLAY = `<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M4 2.5v9l7.5-4.5z" fill="currentColor"/></svg>`;
const dayWord = (d) => d >= 29 ? `${T("{0}-го числа (или в последний день месяца)", d)}` : `${T("{0}-го числа", d)}`;
function niceDate(s) { return dayMonth(new Date(s + "T00:00:00")); }
async function loadRules() {
  state.rules = await api("/recurring");
  if (!state.rules.length) {
    $("rules").innerHTML = `<div class="empty"><h3>${T("Регулярных платежей пока нет")}</h3><p>${T("Добавьте то, что платите или получаете каждый месяц, — например аренду или зарплату. Больше не придётся вводить это вручную.")}</p><button class="btn btn-primary" id="emptyRule">${T("+ Регулярный платёж")}</button></div>`;
    $("emptyRule").onclick = () => openRule();
    return;
  }
  // totals in the main currency: rules on accounts in other currencies are converted by the server
  const sum = (type) => state.rules.filter((r) => r.active && r.type === type).reduce((s, r) => s + Number(r.amount_base ?? r.amount), 0);
  $("rules").innerHTML = `<div class="rows">${state.rules.map((r) => {
    const name = r.category ? r.category.name : (r.type === "income" ? T("Доход") : T("Расход"));
    return `<div class="row rule ${r.active ? "" : "paused"}">
      <div class="dot" style="background:${catColor(r.category?.id)}" aria-hidden="true">${esc(name[0].toUpperCase())}</div>
      <div class="row-main"><div class="row-title">${esc(r.description || name)}${r.active ? "" : `<span class="pill">${T("на паузе")}</span>`}</div>
        <div class="row-note">${T("Каждый месяц {0}{1}{2}", dayWord(r.day_of_month), r.next_date ? ` ${T("· следующий")} <b>${niceDate(r.next_date)}</b>` : "", r.description ? ` · ${esc(name)}` : "")}</div></div>
      <div class="amt num ${r.type}">${r.type === "income" ? "+" : "−"}${shownAmount(r.amount, r.amount_base, r.account?.currency).main}</div>
      <div class="row-actions">
        <button class="icon-btn" data-rule-toggle="${r.id}" aria-label="${r.active ? T("Поставить на паузу") : T("Возобновить")}" title="${r.active ? T("Пауза") : T("Возобновить")}">${r.active ? ICON_PAUSE : ICON_PLAY}</button>
        <button class="icon-btn" data-rule-edit="${r.id}" aria-label="${T("Изменить")}">✎</button>
        <button class="icon-btn" data-rule-del="${r.id}" aria-label="${T("Удалить")}">✕</button>
      </div></div>`;
  }).join("")}</div>
  <div class="list-foot"><span>${T("В месяц: расходы {0}, доходы {1}", money(sum("expense")), money(sum("income")))}</span></div>`;
}
$("rules").addEventListener("click", async (e) => {
  const t = e.target.closest("[data-rule-toggle]"), ed = e.target.closest("[data-rule-edit]"), del = e.target.closest("[data-rule-del]");
  if (t) {
    const r = state.rules.find((x) => x.id === Number(t.dataset.ruleToggle));
    try { await api(`/recurring/${r.id}`, { method: "PATCH", body: JSON.stringify({ active: !r.active }) }); } catch (err) { toast(err.message, true); return; }
    toast(r.active ? T("Платёж на паузе") : T("Платёж возобновлён")); refresh();
  }
  if (ed) openRule(state.rules.find((x) => x.id === Number(ed.dataset.ruleEdit)));
  if (del) {
    const r = state.rules.find((x) => x.id === Number(del.dataset.ruleDel));
    const ok = await confirmBox(T("Удалить регулярный платёж?"), `${T("«{0}» больше не будет добавляться. Уже добавленные операции останутся в истории.", r.description || r.category?.name || T("Платёж"))}`);
    if (!ok) return;
    try { await api(`/recurring/${r.id}`, { method: "DELETE" }); } catch (err) { toast(err.message, true); return; }
    toast(T("Регулярный платёж удалён")); loadRules();
  }
});
