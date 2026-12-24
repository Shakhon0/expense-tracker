// Operations: one-tap quick entry, categories, the list with filters and the add / edit dialog.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Quick entry ---------- */
state.quick = []; state.notesLoaded = false;
function quickChip(q, i) {
  const name = q.description || q.category?.name || (q.type === "income" ? T("Доход") : T("Расход"));
  const letter = (q.category?.name || name)[0].toUpperCase();
  const shown = shownAmount(q.amount, q.amount_base, q.account?.currency).main;
  const title = `${name}${q.description && q.category ? " · " + q.category.name : ""}: ${shown}`;
  return `<button type="button" class="qchip" data-quick="${i}" title="${esc(title)}" aria-label="${T("Добавить: {0}", esc(title))}">
    <i style="background:${catColor(q.category?.id)}" aria-hidden="true">${esc(letter)}</i>${esc(name)}
    <b class="num ${q.type}">${q.type === "income" ? "+" : ""}${shown}</b></button>`;
}
async function loadQuick() {
  try { state.quick = await api("/transactions/suggestions?limit=8"); } catch { state.quick = []; }
  const row = $("quickRow");
  row.hidden = !state.quick.length;
  row.innerHTML = state.quick.length ? `<span class="quick-label">${T("Часто:")}</span>` + state.quick.map(quickChip).join("") : "";
}
function renderQuickDlg() {
  const box = $("quickDlg");
  const show = state.mode === "tx" && !state.editing;
  const items = state.quick.map((q, i) => [q, i]).filter(([q]) => q.type === state.txType);
  box.hidden = !show || !items.length;
  box.innerHTML = show ? items.map(([q, i]) => quickChip(q, i)).join("") : "";
}
function applyQuick(q) {
  setTxType(q.type);
  state.txCat = q.category ? q.category.id : null;
  renderTxCats();
  if (q.account && state.accounts.some((a) => a.id === q.account.id)) { state.txAcc = q.account.id; renderTxAccounts(); }
  setTxAmount(q.amount, q.amount_base, q.account?.currency);
  $("txNote").value = q.description || "";
  $("txError").textContent = "";
  setTimeout(() => { $("txAmount").focus(); $("txAmount").select(); }, 30); // easy to type a different sum
}
async function loadNotes() {
  if (state.notesLoaded) return;
  try {
    const list = await api("/transactions/descriptions?limit=50");
    $("noteList").innerHTML = list.map((d) => `<option value="${esc(d)}"></option>`).join("");
    state.notesLoaded = true;
  } catch {}
}
$("quickRow").addEventListener("click", (e) => {
  const b = e.target.closest("[data-quick]"); if (!b) return;
  openTx(); applyQuick(state.quick[Number(b.dataset.quick)]);
});
$("quickDlg").addEventListener("click", (e) => {
  const b = e.target.closest("[data-quick]"); if (!b) return;
  applyQuick(state.quick[Number(b.dataset.quick)]);
});

/* ---------- Categories ---------- */
async function loadCategories() {
  state.categories = await api("/categories");
  const sel = $("fCat"), cur = sel.value;
  sel.innerHTML = `<option value="">${T("Все категории")}</option>` + state.categories.map((c) => `<option value="${c.id}">${esc(c.name)} (${c.type === "income" ? T("доход") : T("расход")})</option>`).join("");
  sel.value = cur;
  for (const [type, box] of [["expense", "catsExpense"], ["income", "catsIncome"]]) {
    const list = state.categories.filter((c) => c.type === type);
    $(box).innerHTML = list.length ? list.map((c) => `
      <div class="cat-item">
        <span class="dot" style="width:28px;height:28px;border-radius:8px;background:${catColor(c.id)}" aria-hidden="true"></span>
        <span class="name">${esc(c.name)}</span>
        <button class="icon-btn" data-rename="${c.id}" aria-label="${T("Переименовать {0}", esc(c.name))}">✎</button>
        <button class="icon-btn" data-delcat="${c.id}" aria-label="${T("Удалить {0}", esc(c.name))}">✕</button>
      </div>`).join("") : `<p class="hint" style="color:var(--muted)">${T("Пока пусто.")}</p>`;
  }
}

/* ---------- Transactions list ---------- */
function listQuery(offset) {
  const p = new URLSearchParams({ limit: 50, offset, sort: "-date" });
  if (state.period === "month") { const [a, b] = monthRange(); p.set("date_from", a); p.set("date_to", b); }
  if (state.period === "range") {
    if ($("dateFrom").value) p.set("date_from", $("dateFrom").value);
    if ($("dateTo").value) p.set("date_to", $("dateTo").value);
  }
  if ($("fType").value) p.set("type", $("fType").value);
  if ($("fCat").value) p.set("category_id", $("fCat").value);
  if ($("fAcc").value) p.set("account_id", $("fAcc").value);
  if ($("fSearch").value.trim()) p.set("search", $("fSearch").value.trim());
  return p;
}
async function loadList(append = false) {
  const offset = append ? state.items.length : 0;
  let page;
  try { page = await api("/transactions?" + listQuery(offset)); }
  catch (e) { toast(e.message, true); return; }
  state.items = append ? state.items.concat(page.items) : page.items;
  state.total = page.total;
  renderList();
}
function dayTitle(s) {
  const d = new Date(s + "T00:00:00"), today = new Date(); today.setHours(0,0,0,0);
  const diff = Math.round((today - d) / 86400000);
  if (diff === 0) return T("Сегодня");
  if (diff === 1) return T("Вчера");
  return dayMonth(d, d.getFullYear() !== today.getFullYear());
}
function renderList() {
  const box = $("list");
  if (!state.items.length) {
    const noData = !state.categories.length;
    box.innerHTML = `<div class="empty">
      <h3>${noData ? T("Начнём вести учёт") : T("Здесь пока ничего нет")}</h3>
      <p>${noData
        ? T("Сначала создайте категории — например «Еда» или «Зарплата». Можно взять готовый набор и потом поменять под себя.")
        : T("За выбранный период операций нет. Добавьте первую — покупку, зарплату или перевод.")}</p>
      ${noData ? `<button class="btn btn-primary" id="seedBtn">${T("Создать базовые категории")}</button>`
               : `<button class="btn btn-primary" id="emptyAdd">${T("Добавить операцию")}</button>`}
    </div>`;
    $("seedBtn")?.addEventListener("click", seedCategories);
    $("emptyAdd")?.addEventListener("click", () => openTx());
    return;
  }
  const groups = new Map();
  for (const t of state.items) { if (!groups.has(t.date)) groups.set(t.date, []); groups.get(t.date).push(t); }
  let html = "";
  for (const [day, txs] of groups) {
    const sum = txs.reduce((s, t) => s + (t.type === "income" ? 1 : -1) * Number(t.amount_base ?? t.amount), 0);
    html += `<div class="day"><h3><span>${dayTitle(day)}</span><span class="num">${sum >= 0 ? "+" : "−"}${money(Math.abs(sum))}</span></h3><div class="rows">`;
    for (const t of txs) {
      const name = t.category ? t.category.name : (t.type === "income" ? T("Доход") : T("Расход"));
      const cur = t.account?.currency || "CZK", shown = shownAmount(t.amount, t.amount_base, cur);
      const notes = [t.description, state.allAccounts.length > 1 && t.account ? t.account.name : null, t.source === "apple_pay" ? "Apple Pay" : t.source === "android" ? "Android" : null].filter(Boolean);
      html += `<div class="row${t.id === state.flashId ? " flash" : ""}" data-edit="${t.id}" role="button" tabindex="0" aria-label="${T("{0}, {1} {2}. Изменить", esc(name), t.type === "income" ? T("доход") : T("расход"), shown.main)}">
        <div class="dot" style="background:${catColor(t.category?.id)}" aria-hidden="true">${esc(name[0].toUpperCase())}</div>
        <div class="row-main"><div class="row-title">${esc(name)}</div>${notes.length ? `<div class="row-note">${notes.map(esc).join(" · ")}</div>` : ""}</div>
        <div class="amt num ${t.type}">${t.type === "income" ? "+" : "−"}${shown.main}${shown.extra ? `<small>${shown.extra}</small>` : ""}</div>
        <div class="row-actions">
          <button class="icon-btn" data-edit="${t.id}" aria-label="${T("Изменить")}">✎</button>
          <button class="icon-btn" data-del="${t.id}" aria-label="${T("Удалить")}">✕</button>
        </div></div>`;
    }
    html += `</div></div>`;
  }
  html += `<div class="list-foot"><span>${T("Показано {0} из {1}", state.items.length, state.total)}</span>${state.items.length < state.total ? `<button class="link-btn" id="moreBtn">${T("Показать ещё")}</button>` : ""}</div>`;
  box.innerHTML = html;
  $("moreBtn")?.addEventListener("click", () => loadList(true));
}

async function createDefaultCats() {
  for (const [type, names] of Object.entries(DEFAULT_CATS))
    for (const name of names) { try { await api("/categories", { method: "POST", body: JSON.stringify({ name, type }) }); } catch {} }
}
async function seedCategories() {
  await createDefaultCats();
  await loadCategories(); refresh(); toast(T("Категории созданы"));
}

/* ---------- Add / edit dialog ---------- */
function renderTxCats() {
  const list = state.categories.filter((c) => c.type === state.txType);
  $("txCats").innerHTML = list.map((c) => `<button type="button" class="chip" data-cat="${c.id}" aria-pressed="${state.txCat === c.id}">${esc(c.name)}</button>`).join("")
    + `<button type="button" class="chip new" id="chipNew">${T("+ Новая")}</button>`;
}
const svgIcon = (d, size = 20) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const KIND_PATH = {
  card: '<rect x="3" y="6" width="18" height="13" rx="3"/><path d="M3 10h18M7 15h3"/>',
  cash: '<rect x="2.5" y="6.5" width="19" height="11" rx="2"/><circle cx="12" cy="12" r="2.5"/><path d="M6 9.5v5M18 9.5v5"/>',
  savings: '<path d="M4 10l8-5 8 5M5 10v8M19 10v8M9 10v8M15 10v8M3 20h18"/>',
  other: '<path d="M4 7a2 2 0 0 1 2-2h4l2 2h6a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/>',
};
const KIND_ICON = Object.fromEntries(Object.entries(KIND_PATH).map(([k, d]) => [k, svgIcon(d)]));
const KIND_ICON_SM = Object.fromEntries(Object.entries(KIND_PATH).map(([k, d]) => [k, svgIcon(d, 15)]));
function currentTxAccount() { return state.allAccounts.find((a) => a.id === state.txAcc) || state.accounts[0]; }
function renderTxAccounts() {
  const list = state.accounts.slice();
  const cur = currentTxAccount();
  if (cur && !list.some((a) => a.id === cur.id)) list.push(cur); // editing an operation on an archived account
  $("rowAccount").hidden = list.length < 2;
  $("txAccounts").innerHTML = list.map((a) => `<button type="button" class="chip" data-acc="${a.id}" aria-pressed="${cur && cur.id === a.id}" style="display:inline-flex;align-items:center;gap:6px">${KIND_ICON_SM[a.kind] || ""}${esc(a.name)}${a.currency !== state.base ? ` (${CUR[a.currency]})` : ""}</button>`).join("");
  $("txCur").textContent = CUR[state.txTyped || state.base];  // amounts are typed in the main currency (or the one said aloud)
  updateTxConversion();
}
// Under the amount: what it will be on an account in another currency.
function updateTxConversion() {
  const acc = currentTxAccount(), note = $("txConv");
  const a = parseAmount($("txAmount").value);
  const typed = state.txTyped || state.base;
  const est = acc && acc.currency !== typed && a > 0 ? convertCur(a, typed, acc.currency) : null;
  note.hidden = est == null;
  if (est != null) note.textContent = T("≈ {0} на счёт «{1}» по курсу ЧНБ", money(est.toFixed(2), acc.currency), acc.name);
}
$("txAmount").addEventListener("input", updateTxConversion);
// Puts a stored amount into the form in the main currency and remembers it, so an unchanged
// amount is not sent back (re-converting it could move the account's sum by a heller).
function setTxAmount(amount, base, cur) {
  let v = "";
  if (amount != null) {
    cur = cur || "CZK";
    let main = base != null ? Number(base) : cur === state.base ? Number(amount) : convertCur(amount, cur, state.base);
    if (main == null) main = Number(amount);
    v = String(Math.round(main * 100) / 100).replace(".", ",");
  }
  $("txAmount").value = v;
  state.txAmountShown = v;
}
$("txAccounts").addEventListener("click", (e) => {
  const b = e.target.closest("[data-acc]"); if (!b) return;
  state.txAcc = Number(b.dataset.acc); renderTxAccounts();
});
function setTxType(type) {
  state.txType = type;
  document.querySelectorAll(".type-switch button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.type === type));
  const c = state.categories.find((c) => c.id === state.txCat);
  if (!c || c.type !== type) state.txCat = null;
  renderTxCats();
  renderQuickDlg();
}
function setMode(mode, editing) {
  state.mode = mode;
  state.txTyped = state.base;
  $("rowDate").hidden = mode === "rule";
  $("rowDay").hidden = mode !== "rule";
  $("rowRepeat").hidden = mode === "rule" || !!editing;
  document.querySelector(".type-switch").hidden = mode === "rule" && !!editing; // type of an existing rule can't change
  $("txRepeat").checked = false;
}
function openRule(rule = null) {
  setMode("rule", rule);
  state.editing = rule;
  $("txTitle").textContent = rule ? T("Изменить регулярный платёж") : T("Регулярный платёж");
  setTxAmount(rule?.amount, rule?.amount_base, rule?.account?.currency);
  $("txDay").value = rule ? rule.day_of_month : new Date().getDate();
  $("txNote").value = rule?.description ?? "";
  $("txNote").placeholder = T("Например, аренда комнаты");
  $("txError").textContent = "";
  $("txDelete").hidden = true;
  state.txCat = rule?.category?.id ?? null;
  state.txAcc = rule?.account?.id ?? state.accounts[0]?.id ?? null;
  renderTxAccounts();
  setTxType(rule ? rule.type : "expense");
  $("txDialog").showModal();
  setTimeout(() => $("txAmount").focus(), 30);
}
function openTx(tx = null) {
  setMode("tx", tx);
  $("txNote").placeholder = T("Например, продукты в Lidl");
  state.editing = tx;
  $("txTitle").textContent = tx ? T("Изменить операцию") : T("Новая операция");
  setTxAmount(tx?.amount, tx?.amount_base, tx?.account?.currency);
  $("txDate").value = tx ? tx.date : iso(new Date());
  $("txNote").value = tx?.description ?? "";
  $("txError").textContent = "";
  $("txDelete").hidden = !tx;
  state.txCat = tx?.category?.id ?? null;
  state.txAcc = tx?.account?.id ?? state.accounts[0]?.id ?? null;
  renderTxAccounts();
  setTxType(tx ? tx.type : "expense");
  loadNotes();
  $("txDialog").showModal();
  setTimeout(() => $("txAmount").focus(), 30);
}
async function saveTx(e) {
  e.preventDefault();
  const raw = $("txAmount").value.replace(/\s/g, "").replace(",", ".");
  const amount = Number(raw);
  if (!raw || !isFinite(amount) || amount <= 0) { $("txError").textContent = T("Введите сумму больше нуля, например 250 или 99,90"); $("txAmount").focus(); return; }
  if (state.mode === "rule") return saveRule(amount);
  if (!$("txDate").value) { $("txError").textContent = T("Укажите дату"); return; }
  const body = { amount: amount.toFixed(2), currency: state.txTyped || state.base, type: state.txType, date: $("txDate").value, description: $("txNote").value.trim() || null, category_id: state.txCat, account_id: currentTxAccount()?.id ?? null };
  if (state.editing && $("txAmount").value === state.txAmountShown) { delete body.amount; delete body.currency; }
  try {
    const saved = state.editing
      ? await api(`/transactions/${state.editing.id}`, { method: "PATCH", body: JSON.stringify(body) })
      : await api("/transactions", { method: "POST", body: JSON.stringify(body) });
    state.flashId = saved?.id ?? null;
    setTimeout(() => { state.flashId = null; }, 2500);
  } catch (err) { $("txError").textContent = err.message; return; }
  let repeatNote = "";
  if (!state.editing && $("txRepeat").checked) {
    // this month's payment was just added by hand, so the rule starts next month
    const d = new Date(body.date + "T00:00:00"), next = new Date(d.getFullYear(), d.getMonth() + 1, 1);
    try {
      await api("/recurring", { method: "POST", body: JSON.stringify({
        amount: body.amount, currency: body.currency, type: body.type, category_id: body.category_id, description: body.description,
        account_id: body.account_id, day_of_month: d.getDate(), start_date: iso(next) }) });
      repeatNote = T(" и будет повторяться каждый месяц");
    } catch (err) { toast(T("Операция сохранена, но повтор не создан: ") + err.message, true); }
  }
  $("txDialog").close();
  let msg = state.editing ? T("Изменения сохранены") : (state.txType === "income" ? T("Доход добавлен") : T("Расход добавлен")) + repeatNote;
  let overLimit = false;
  if (body.type === "expense" && body.category_id) {
    const [by, bm] = body.date.split("-").map(Number);
    try {
      const b = (await api(`/budgets?year=${by}&month=${bm}`)).find((x) => x.category_id === body.category_id);
      if (b) overLimit = Number(b.remaining) < 0;
      if (b) msg += Number(b.remaining) >= 0 ? ` ${T("· по «{0}» осталось {1}", b.category_name, money(b.remaining))}` : ` ${T("· лимит «{0}» превышен на {1}", b.category_name, money(-b.remaining))}`;
    } catch {}
  }
  toast(msg, overLimit);
  // jump to the month of the saved operation so the person sees it
  const [y, m] = body.date.split("-").map(Number);
  if (state.period === "month") { state.year = y; state.month = m; }
  refresh();
}
async function saveRule(amount) {
  const body = { amount: amount.toFixed(2), currency: state.base, category_id: state.txCat, description: $("txNote").value.trim() || null, day_of_month: Number($("txDay").value), account_id: currentTxAccount()?.id ?? null };
  if (state.editing && $("txAmount").value === state.txAmountShown) { delete body.amount; delete body.currency; }
  try {
    if (state.editing) await api(`/recurring/${state.editing.id}`, { method: "PATCH", body: JSON.stringify(body) });
    else await api("/recurring", { method: "POST", body: JSON.stringify({ ...body, type: state.txType }) });
  } catch (err) { $("txError").textContent = err.message; return; }
  $("txDialog").close();
  toast(state.editing ? T("Регулярный платёж изменён") : T("Регулярный платёж создан"));
  refresh();
}
async function deleteTx(id) {
  const t = state.items.find((x) => x.id === id) || state.editing;
  const ok = await confirmBox(T("Удалить операцию?"), t ? `${T("{0}, {1}. Вернуть её не получится.", t.category?.name ?? (t.type === "income" ? T("Доход") : T("Расход")), shownAmount(t.amount, t.amount_base, t.account?.currency).main)}` : "");
  if (!ok) return;
  try { await api(`/transactions/${id}`, { method: "DELETE" }); } catch (e) { toast(e.message, true); return; }
  $("txDialog").close();
  const row = document.querySelector(`#list .row[data-edit="${id}"]`);
  if (row && !matchMedia("(prefers-reduced-motion: reduce)").matches) { row.classList.add("leaving"); await new Promise((r) => setTimeout(r, 200)); }
  toast(T("Операция удалена")); refresh();
}
