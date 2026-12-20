// Accounts (card, cash, savings in any currency) and transfers between them.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Accounts & transfers ---------- */
const KIND_NAME = { card: T("Карта"), cash: T("Наличные"), savings: T("Сбережения"), other: T("Счёт") };
async function loadAccounts() {
  const data = await api("/accounts?include_archived=true");
  state.base = data.base_currency || "CZK";
  $("baseCurBtn").textContent = `${T("Основная валюта: {0}", CUR[state.base])}`;
  updateMoreLabels();
  state.allAccounts = data.accounts;
  state.accounts = data.accounts.filter((a) => !a.archived);
  state.rates = data.rates;
  const sel = $("fAcc"), cur = sel.value;
  sel.innerHTML = `<option value="">${T("Все счета")}</option>` + state.allAccounts.map((a) => `<option value="${a.id}">${esc(a.name)}${a.archived ? T(" (архив)") : ""}</option>`).join("");
  sel.value = cur;
  $("fAccRow").hidden = state.allAccounts.length < 2;
  let transfers = [];
  try { transfers = await api("/transfers?limit=10"); } catch {}
  renderAccounts(data, transfers);
}
function accRow(a) {
  const bal = Number(a.balance);
  return `<div class="row acc ${a.archived ? "archived" : ""}" data-acc-edit="${a.id}" role="button" tabindex="0" aria-label="${T("Счёт {0}: изменить", esc(a.name))}">
    <div class="dot acc-kind" aria-hidden="true">${KIND_ICON[a.kind] || KIND_ICON.other}</div>
    <div class="row-main"><div class="row-title">${esc(a.name)}${a.archived ? `<span class="pill">${T("архив")}</span>` : ""}</div>
      <div class="row-note">${KIND_NAME[a.kind] || T("Счёт")}${a.currency !== state.base ? " · " + a.currency : ""}${a.wallet_card ? " · Apple Pay" : ""}</div></div>
    <div class="amt num ${bal < 0 ? "neg" : ""}">${bal < 0 ? "−" : ""}${money(Math.abs(bal), a.currency)}${a.currency !== state.base && a.balance_base != null ? `<small>≈ ${money(a.balance_base)}</small>` : ""}</div>
    <div class="row-actions">
      <button class="icon-btn" data-acc-edit="${a.id}" aria-label="${T("Изменить счёт {0}", esc(a.name))}">✎</button>
    </div></div>`;
}
function renderAccounts(data, transfers) {
  const active = data.accounts.filter((a) => !a.archived), archived = data.accounts.filter((a) => a.archived);
  const foreign = [...new Set(active.map((a) => a.currency).filter((c) => c !== state.base))];
  const rateIn = (c) => Number(data.rates[c]) / Number(data.rates[state.base] || 1);
  const rateLine = foreign.filter((c) => data.rates[c]).map((c) => `1 ${CUR[c]} = ${fmt.format(rateIn(c))} ${CUR[state.base]}`).join(" · ");
  let html = `<div class="acc-total"><span>${T("Итого по счетам")}</span><b class="num">${money(data.total_base)}</b></div>`;
  if (rateLine) html += `<p class="data-hint" style="margin:-6px 4px 12px">${T("Курс ЧНБ на сегодня: {0}", rateLine)}</p>`;
  html += `<div class="rows">${active.map(accRow).join("")}</div>`;
  if (active.length === 1) html += `<p class="data-hint" style="margin:10px 4px">${T("Добавьте наличные, вторую карту или сбережения — и переводите между ними кнопкой ⇄.")}</p>`;
  if (transfers.length) {
    html += `<h3 class="section-title"><span>${T("Последние переводы")}</span></h3><div class="rows">${transfers.map((t) => `
      <div class="row tr">
        <div class="dot" style="background:var(--fill);color:var(--primary)" aria-hidden="true">⇄</div>
        <div class="row-main"><div class="row-title">${esc(t.from_account.name)} → ${esc(t.to_account.name)}</div>
          <div class="row-note">${niceDate(t.date)}${t.description ? " · " + esc(t.description) : ""}</div></div>
        <div class="amt num">${money(t.amount_from, t.from_account.currency)}${t.from_account.currency !== t.to_account.currency ? `<small>→ ${money(t.amount_to, t.to_account.currency)}</small>` : ""}</div>
        <div class="row-actions"><button class="icon-btn" data-tr-del="${t.id}" aria-label="${T("Удалить перевод")}">✕</button></div>
      </div>`).join("")}</div>`;
  }
  if (archived.length) html += `<h3 class="section-title"><span>${T("Архив")}</span></h3><div class="rows">${archived.map(accRow).join("")}</div>`;
  $("accountsBox").innerHTML = html;
}
$("accountsBox").addEventListener("keydown", (e) => {
  if (e.key !== "Enter" && e.key !== " ") return;
  const r = e.target.closest(".row[data-acc-edit]"); if (!r || e.target !== r) return;
  e.preventDefault(); openAccount(state.allAccounts.find((a) => a.id === Number(r.dataset.accEdit)));
});
$("accountsBox").addEventListener("click", async (e) => {
  const ed = e.target.closest("[data-acc-edit]"), del = e.target.closest("[data-tr-del]");
  if (ed) openAccount(state.allAccounts.find((a) => a.id === Number(ed.dataset.accEdit)));
  if (del) {
    if (!(await confirmBox(T("Удалить перевод?"), T("Остатки на обоих счетах вернутся к тому, что было до перевода.")))) return;
    try { await api(`/transfers/${del.dataset.trDel}`, { method: "DELETE" }); } catch (err) { toast(err.message, true); return; }
    toast(T("Перевод удалён")); loadAccounts();
  }
});

let accEditing = null, accKind = "card";
function setAccKind(k) { accKind = k; $("accKinds").querySelectorAll("[data-kind]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.kind === k)); }
$("accKinds").onclick = (e) => { const b = e.target.closest("[data-kind]"); if (b) setAccKind(b.dataset.kind); };
function openAccount(a = null) {
  accEditing = a;
  $("accTitle").textContent = a ? T("Счёт") : T("Новый счёт");
  $("accName").value = a?.name ?? "";
  $("accCur").value = a?.currency ?? state.base;
  $("accCur").disabled = !!(a && a.operations_count);
  $("accCurNote").hidden = !(a && a.operations_count);
  $("accInitial").value = a ? String(Number(a.initial_balance)).replace(".", ",") : "";
  $("accWallet").value = a?.wallet_card ?? "";
  $("accError").textContent = "";
  setAccKind(a?.kind ?? "card");
  const rm = $("accRemove");
  rm.hidden = !a;
  if (a) rm.textContent = a.archived ? T("Вернуть из архива") : a.operations_count ? T("В архив") : T("Удалить");
  $("accDialog").showModal();
  setTimeout(() => $("accName").focus(), 30);
}
$("addAccount").onclick = () => openAccount();
$("accCancel").onclick = () => $("accDialog").close();
$("accForm").onsubmit = async (e) => {
  e.preventDefault();
  const name = $("accName").value.trim();
  if (!name) return ($("accError").textContent = T("Введите название"));
  const initial = $("accInitial").value.trim() ? parseAmount($("accInitial").value) : 0;
  if (!isFinite(initial)) return ($("accError").textContent = T("Остаток — это число, например 12 500 или -300"));
  const body = { name, kind: accKind, initial_balance: initial.toFixed(2), wallet_card: $("accWallet").value.trim() || null };
  if (!$("accCur").disabled) body.currency = $("accCur").value;
  try {
    if (accEditing) await api(`/accounts/${accEditing.id}`, { method: "PATCH", body: JSON.stringify(body) });
    else await api("/accounts", { method: "POST", body: JSON.stringify(body) });
  } catch (err) { $("accError").textContent = err.message; return; }
  $("accDialog").close(); toast(accEditing ? T("Счёт сохранён") : T("Счёт добавлен")); refresh();
};
$("accRemove").onclick = async () => {
  const a = accEditing; if (!a) return;
  try {
    if (a.archived) await api(`/accounts/${a.id}`, { method: "PATCH", body: JSON.stringify({ archived: false }) });
    else if (a.operations_count) {
      if (!(await confirmBox(T("Убрать счёт в архив?"), T("Операции останутся в истории и в итогах, но новые на этот счёт добавлять будет нельзя. Вернуть можно в любой момент.")))) return;
      await api(`/accounts/${a.id}`, { method: "PATCH", body: JSON.stringify({ archived: true }) });
    } else {
      if (!(await confirmBox(T("Удалить счёт?"), `${T("«{0}» пустой, он просто исчезнет.", a.name)}`))) return;
      await api(`/accounts/${a.id}`, { method: "DELETE" });
    }
  } catch (err) { $("accError").textContent = err.message; return; }
  $("accDialog").close(); toast(T("Готово")); refresh();
};

function trTypedCurrency(src, dst) { return src && dst && src.currency === dst.currency ? state.base : src?.currency || state.base; }
function trAccounts() { return [state.allAccounts.find((a) => a.id === Number($("trFrom").value)), state.allAccounts.find((a) => a.id === Number($("trTo").value))]; }
function updateTransferForm() {
  const [src, dst] = trAccounts();
  const differ = src && dst && src.currency !== dst.currency;
  // between two accounts in one currency the amount is typed in the main currency, like everywhere;
  // between currencies the form keeps each account's own (that is what the bank shows)
  const typed = trTypedCurrency(src, dst);
  $("trAmountLabel").textContent = src ? `${T("Сумма, {0}", CUR[typed])}` : T("Сумма");
  $("trToRow").hidden = !differ;
  const a0 = parseAmount($("trAmount").value);
  const est = !differ && src && typed !== src.currency && a0 > 0 ? convertCur(a0, typed, src.currency) : null;
  $("trRateNote").hidden = !differ && est == null;
  if (!differ && est != null) $("trRateNote").textContent = T("≈ {0} по курсу ЧНБ", money(est.toFixed(2), src.currency));
  if (differ) {
    $("trAmountToLabel").textContent = `${T("Пришло, {0}", CUR[dst.currency])}`;
    const a = parseAmount($("trAmount").value), rs = Number(state.rates[src.currency]), rd = Number(state.rates[dst.currency]);
    const est = isFinite(a) && a > 0 && rs && rd ? a * rs / rd : null;
    $("trRateNote").textContent = est ? `${T("По курсу ЧНБ это ≈ {0}. Если банк дал другую сумму — впишите её в «Пришло».", money(est.toFixed(2), dst.currency))}` : T("Если «Пришло» не заполнить, сумма посчитается по курсу ЧНБ.");
  }
}
function openTransfer() {
  if (state.accounts.length < 2) { toast(T("Сначала добавьте второй счёт — например «Наличные»")); openAccount(); return; }
  const opts = state.accounts.map((a) => `<option value="${a.id}">${esc(a.name)} (${CUR[a.currency]})</option>`).join("");
  $("trFrom").innerHTML = opts; $("trTo").innerHTML = opts;
  $("trFrom").value = state.accounts[0].id; $("trTo").value = state.accounts[1].id;
  ["trAmount", "trAmountTo", "trNote"].forEach((id) => ($(id).value = ""));
  $("trDate").value = iso(new Date());
  $("trError").textContent = "";
  updateTransferForm();
  $("trDialog").showModal();
  setTimeout(() => $("trAmount").focus(), 30);
}
$("addTransfer").onclick = openTransfer;
["trFrom", "trTo"].forEach((id) => $(id).addEventListener("change", updateTransferForm));
$("trAmount").addEventListener("input", updateTransferForm);
$("trCancel").onclick = () => $("trDialog").close();
$("trForm").onsubmit = async (e) => {
  e.preventDefault();
  const [src, dst] = trAccounts();
  if (!src || !dst || src.id === dst.id) return ($("trError").textContent = T("Выберите два разных счёта"));
  const amount = parseAmount($("trAmount").value);
  if (!(amount > 0)) return ($("trError").textContent = T("Введите сумму больше нуля"));
  const body = { from_account_id: src.id, to_account_id: dst.id, amount: amount.toFixed(2), currency: trTypedCurrency(src, dst), date: $("trDate").value || null, description: $("trNote").value.trim() || null };
  if (!$("trToRow").hidden && $("trAmountTo").value.trim()) {
    const to = parseAmount($("trAmountTo").value);
    if (!(to > 0)) return ($("trError").textContent = T("«Пришло» — сумма больше нуля"));
    body.amount_to = to.toFixed(2);
  }
  try { await api("/transfers", { method: "POST", body: JSON.stringify(body) }); } catch (err) { $("trError").textContent = err.message; return; }
  $("trDialog").close(); toast(T("Перевод сохранён")); loadAccounts();
};
