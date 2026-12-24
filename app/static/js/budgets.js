// Budgets screen: monthly limits per category, and turning budget notifications (Web Push) on and off.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Budgets ---------- */
async function loadBudgets() {
  state.budgets = await api(`/budgets?year=${state.year}&month=${state.month}`);
  renderBudgets(); renderAlerts();
}
function renderAlerts() {
  // one quiet line on the home screen; the categories unfold on a tap
  const bad = state.budgets.filter((b) => b.status !== "ok"), over = bad.filter((b) => b.status === "over").length;
  $("limits").hidden = !bad.length;
  $("limits").classList.toggle("over", over > 0);
  $("limitsSum").textContent = [over && T("Лимит превышен: {0}", over), bad.length > over && T("Лимит почти потрачен: {0}", bad.length - over)].filter(Boolean).join(" · ");
  $("alerts").innerHTML = bad.map((b) => b.status === "over"
    ? `<div class="alert over"><span><b>${esc(b.category_name)}</b>${T(": лимит превышен на {0}", money(-b.remaining))}</span><button data-goto="budgets">${T("Бюджеты")}</button></div>`
    : `<div class="alert"><span><b>${esc(b.category_name)}</b>${T(": осталось {0} из {1}", money(b.remaining), money(b.limit))}</span><button data-goto="budgets">${T("Бюджеты")}</button></div>`).join("");
}
keepOpen($("limits"), "md_open_limits");
function renderBudgets() {
  const expenseCats = state.categories.filter((c) => c.type === "expense");
  if (!expenseCats.length) {
    $("budgets").innerHTML = `<div class="empty"><h3>${T("Нет категорий расходов")}</h3><p>${T("Бюджет задаётся для категории. Возьмите готовый набор — потом его можно поменять в «Ещё → Категории».")}</p><button class="btn btn-primary" id="budgetSeed">${T("Создать базовые категории")}</button></div>`;
    $("budgetSeed").onclick = seedCategories;
    return;
  }
  const byCat = new Map(state.budgets.map((b) => [b.category_id, b]));
  const editRow = (id, value) => state.budgetEdit === id ? `
    <form class="budget-edit" data-budget-form="${id}">
      <input inputmode="decimal" value="${value ?? ""}" placeholder="${T("Лимит, {0}", CUR[state.base])}" aria-label="${T("Лимит в месяц")}" autocomplete="off" autofocus>
      <button class="btn btn-primary">${T("Сохранить")}</button>
      <button type="button" class="btn btn-ghost" data-budget-cancel>${T("Отмена")}</button>
      ${value != null ? `<button type="button" class="link-btn" style="color:var(--expense)" data-budget-del="${id}">${T("Убрать лимит")}</button>` : ""}
    </form>` : "";

  const withB = state.budgets.map((b) => {
    const left = Number(b.remaining);
    const note = left >= 0 ? `${T("Осталось {0}", money(left))}` : `${T("Перерасход {0}", money(-left))}`;
    return `<div class="budget ${b.status}">
      <div class="budget-top"><span class="name">${esc(b.category_name)}</span>
        <span class="nums num"><b>${money(b.spent)}</b> ${T("из {0}", money(b.limit))}</span>
        <button class="icon-btn" data-budget-edit="${b.category_id}" aria-label="${T("Изменить лимит")}">✎</button></div>
      <div class="track"><i style="width:${Math.min(100, b.percent)}%"></i></div>
      <div class="budget-note"><span>${note}</span><span>${pct(b.percent)}</span></div>
      ${b.limit_currency && b.limit_currency !== state.base ? `<div class="budget-orig">${T("Лимит задан как {0}, пересчитан по курсу ЧНБ", `<span class="num">${money(b.limit_original, b.limit_currency)}</span>`)}</div>` : ""}
      ${editRow(b.category_id, Number(b.limit))}
    </div>`;
  }).join("");
  const without = expenseCats.filter((c) => !byCat.has(c.id)).map((c) => `
    <div class="budget-none" style="flex-wrap:wrap"><span class="name">${esc(c.name)}</span>
      ${state.budgetEdit === c.id ? "" : `<button class="link-btn" data-budget-edit="${c.id}">${T("Задать лимит")}</button>`}
      ${state.budgetEdit === c.id ? `<div style="flex-basis:100%">${editRow(c.id, null)}</div>` : ""}
    </div>`).join("");

  const askPush = withB && push.supported && push.on === false && !push.dismissed
    ? `<div class="notify-card"><span>${T("Получать уведомление, когда лимит почти исчерпан?")}</span><button class="btn btn-ghost" data-notify-open>${T("Включить")}</button><button class="icon-btn" data-notify-dismiss aria-label="${T("Скрыть")}">✕</button></div>` : "";
  $("budgets").innerHTML = askPush +
    (withB ? `<div class="budget-list">${withB}</div>` : `<div class="empty" style="padding:28px"><h3>${T("Лимитов пока нет")}</h3><p>${T("Выберите категорию ниже и задайте, сколько готовы тратить на неё в месяц.")}</p></div>`)
    + (without ? `<h3 class="sub-title">${T("Без лимита")}</h3><div class="budget-list">${without}</div>` : "");
  $("budgets").querySelector("[autofocus]")?.focus();
}
$("budgets").addEventListener("click", async (e) => {
  if (e.target.closest("[data-notify-open]")) return openNotify();
  if (e.target.closest("[data-notify-dismiss]")) { push.dismissed = true; store.set("md_push_hide", "1"); renderBudgets(); return; }
  const ed = e.target.closest("[data-budget-edit]"), cancel = e.target.closest("[data-budget-cancel]"), del = e.target.closest("[data-budget-del]");
  if (ed) { state.budgetEdit = Number(ed.dataset.budgetEdit); renderBudgets(); }
  if (cancel) { state.budgetEdit = null; renderBudgets(); }
  if (del) {
    try { await api(`/budgets/${del.dataset.budgetDel}`, { method: "DELETE" }); } catch (err) { toast(err.message, true); return; }
    state.budgetEdit = null; toast(T("Лимит убран")); loadBudgets();
  }
});
$("budgets").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target.closest("[data-budget-form]"), input = form.querySelector("input");
  const amount = Number(input.value.replace(/\s/g, "").replace(",", "."));
  if (!isFinite(amount) || amount <= 0) { toast(T("Введите лимит больше нуля"), true); input.focus(); return; }
  try { await api(`/budgets/${form.dataset.budgetForm}`, { method: "PUT", body: JSON.stringify({ amount: amount.toFixed(2) }) }); }
  catch (err) { toast(err.message, true); return; }
  state.budgetEdit = null; toast(T("Лимит сохранён")); loadBudgets();
});

/* ---------- Budget notifications (Web Push) ---------- */
const isIOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const push = {
  supported: "serviceWorker" in navigator && "PushManager" in window && "Notification" in window,
  on: null, // null = not known yet
  dismissed: store.get("md_push_hide") === "1",
};
const b64ToBytes = (s) => { const b = atob((s + "===".slice((s.length + 3) % 4)).replace(/-/g, "+").replace(/_/g, "/")); return Uint8Array.from(b, (c) => c.charCodeAt(0)); };
async function currentSub() {
  if (!push.supported) return null;
  const reg = await navigator.serviceWorker.ready;
  return reg.pushManager.getSubscription();
}
async function refreshPushState() {
  let on = false;
  try {
    const sub = await currentSub();
    if (sub) on = (await api("/push/status", { method: "POST", body: JSON.stringify({ endpoint: sub.endpoint }) })).on;
  } catch {}
  push.on = on;
  $("moreNotify").textContent = on ? T("Включены") : T("Выключены");
  return on;
}
function renderNotify() {
  const st = $("notifyState"), btn = $("notifyToggle");
  $("notifyIos").hidden = !(isIOS && !standalone);
  btn.hidden = false;
  if (!push.supported) {
    st.textContent = isIOS && !standalone ? T("Сначала добавьте приложение на экран «Домой».") : T("Этот браузер не умеет показывать уведомления.");
    btn.hidden = true; return;
  }
  if (Notification.permission === "denied") {
    st.textContent = T("Уведомления запрещены в настройках. Разрешите их для этого сайта и попробуйте снова.");
    btn.hidden = true; return;
  }
  st.textContent = push.on ? T("Включены на этом устройстве.") : T("Выключены на этом устройстве.");
  btn.textContent = push.on ? T("Выключить") : T("Включить");
  btn.className = push.on ? "btn btn-ghost" : "btn btn-primary";
}
async function openNotify() {
  $("notifyState").textContent = "";
  $("notifyDialog").showModal();
  if (push.supported && push.on === null) await refreshPushState();
  renderNotify();
}
$("notifyClose").onclick = () => $("notifyDialog").close();
$("notifyToggle").onclick = async () => {
  const btn = $("notifyToggle"); btn.disabled = true;
  try {
    if (push.on) {
      const sub = await currentSub();
      if (sub) { await api("/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint: sub.endpoint }) }); await sub.unsubscribe(); }
      push.on = false; toast(T("Уведомления выключены"));
    } else {
      // the permission question must come straight from the tap (iPhone requires it)
      const perm = await Notification.requestPermission();
      if (perm !== "granted") { renderNotify(); if (perm !== "denied") toast(T("Без разрешения уведомления не придут"), true); return; }
      const { public_key } = await api("/push/key");
      const reg = await navigator.serviceWorker.ready;
      const sub = (await reg.pushManager.getSubscription()) || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(public_key) });
      await api("/push/subscribe", { method: "POST", body: JSON.stringify(sub.toJSON()) });
      push.on = true; toast(T("Уведомления включены"));
    }
  } catch (err) { toast(err.message || T("Не получилось. Попробуйте ещё раз."), true); }
  finally { btn.disabled = false; $("moreNotify").textContent = push.on ? T("Включены") : T("Выключены"); renderNotify(); if (state.budgets) renderBudgets(); renderOnboarding(); }
};
// a tapped notification opens the budgets screen
if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", (e) => {
  if (e.data?.type === "open" && String(e.data.url).includes("#budgets") && !$("app").hidden) showTab("budgets");
});
