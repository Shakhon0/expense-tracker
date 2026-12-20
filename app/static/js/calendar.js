// Calendar view and analytics: spending per day, per category, per month.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Calendar + analytics ---------- */
const DOW = Array.from({ length: 7 }, (_, i) => cap(new Intl.DateTimeFormat(LOCALE, { weekday: "short" }).format(new Date(2026, 5, 1 + i))).replace(/\.$/, "")); // 1 June 2026 is a Monday
const shortMoney = (v) => { v = Number(v); return v >= 10000 ? fmt.format(Math.round(v / 1000)) + "k" : fmt.format(Math.round(v)); };
state.calDay = null; state.calDays = [];
async function loadCalendar() {
  $("calMonth").textContent = `${MONTHS[state.month - 1]} ${state.year}`;
  state.calDays = await api(`/stats/daily?year=${state.year}&month=${state.month}`);
  renderCalendar();
  if (state.calDay && state.calDay.slice(0, 7) === `${state.year}-${pad(state.month)}`) showDay(state.calDay);
  else showMonthView();
}
function renderCalendar() {
  const byDate = new Map(state.calDays.map((d) => [d.date, d]));
  const maxExp = Math.max(1, ...state.calDays.map((d) => Number(d.expense)));
  const first = new Date(state.year, state.month - 1, 1);
  const lead = (first.getDay() + 6) % 7; // Monday-first
  const days = new Date(state.year, state.month, 0).getDate();
  const today = iso(new Date());
  let html = DOW.map((d) => `<div class="cal-dow">${d}</div>`).join("");
  for (let i = 0; i < lead; i++) html += `<div class="cal-day empty" aria-hidden="true"></div>`;
  for (let d = 1; d <= days; d++) {
    const key = `${state.year}-${pad(state.month)}-${pad(d)}`, st = byDate.get(key);
    const exp = st ? Number(st.expense) : 0, inc = st ? Number(st.income) : 0;
    const label = `${dayMonth(new Date(state.year, state.month - 1, d))}: ` + (st ? `${T("потрачено {0}, пришло {1}", money(exp), money(inc))}` : T("операций нет"));
    html += `<button class="cal-day${key === today ? " today" : ""}${key > today ? " future" : ""}" data-day="${key}" aria-pressed="${state.calDay === key}" aria-label="${label}">
      <span class="d">${d}</span>
      ${exp ? `<span class="e num">−${shortMoney(exp)}</span>` : ""}
      ${inc ? `<span class="i num">+${shortMoney(inc)}</span>` : ""}
      ${exp ? `<span class="heat" style="width:${Math.max(12, exp / maxExp * 100)}%"></span>` : ""}
    </button>`;
  }
  $("calGrid").innerHTML = html;
}
function showMonthView() {
  state.calDay = null;
  $("dayView").hidden = true; $("monthView").hidden = false;
  $("calGrid").querySelectorAll("[data-day]").forEach((b) => b.setAttribute("aria-pressed", "false"));
}
async function showDay(key) {
  state.calDay = key;
  $("calGrid").querySelectorAll("[data-day]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.day === key)));
  $("monthView").hidden = true; $("dayView").hidden = false;
  const d = new Date(key + "T00:00:00");
  $("dayView").innerHTML = `<button class="back-link" id="dayBack">${T("← Весь месяц")}</button><h3>${cap(dayMonthWeekday(d))}</h3><p class="hint" style="color:var(--muted)">${T("Загружаю…")}</p>`;
  $("dayBack").onclick = showMonthView;
  let page;
  try { page = await api(`/transactions?date_from=${key}&date_to=${key}&limit=200&sort=-amount`); } catch (e) { toast(e.message, true); return; }
  if (state.calDay !== key) return; // user clicked another day meanwhile
  // amount is in the account's currency; amount_base is the same money in the main currency
  // only amounts really converted to the main currency are added up (no rate yet → left out)
  const inBase = (t) => t.amount_base != null ? Number(t.amount_base)
    : (t.account?.currency || state.base) === state.base ? Number(t.amount) : 0;
  const inc = page.items.filter((t) => t.type === "income").reduce((s, t) => s + inBase(t), 0);
  const exp = page.items.filter((t) => t.type === "expense").reduce((s, t) => s + inBase(t), 0);
  const avg = Number(state.monthStats?.daily_avg_expense || 0);
  const cmp = exp && avg ? (exp > avg ? `${T("на {0} больше, чем в среднем за день", money(exp - avg))}` : `${T("на {0} меньше, чем в среднем за день", money(avg - exp))}`) : "";
  $("dayView").innerHTML = `<button class="back-link" id="dayBack">${T("← Весь месяц")}</button>
    <h3>${cap(dayMonthWeekday(d))}</h3>
    <div class="facts">
      <div class="fact"><span>${T("Потрачено")}</span><b class="num" style="color:var(--expense)">${money(exp)}</b></div>
      <div class="fact"><span>${T("Пришло")}</span><b class="num" style="color:var(--income)">${money(inc)}</b></div>
      <div class="fact"><span>${T("Операций")}</span><b class="num">${page.total}</b></div>
    </div>
    ${cmp ? `<p style="color:var(--muted);font-size:14px;margin:-6px 0 12px">${T("Расходы {0}.", cmp)}</p>` : ""}
    <div class="day-ops">${page.items.length ? `<div class="rows">${page.items.map((t) => {
      const name = t.category ? t.category.name : (t.type === "income" ? T("Доход") : T("Расход"));
      return `<div class="row"><div class="dot" style="background:${catColor(t.category?.id)}" aria-hidden="true">${esc(name[0].toUpperCase())}</div>
        <div class="row-main"><div class="row-title">${esc(name)}</div>${t.description ? `<div class="row-note">${esc(t.description)}</div>` : ""}</div>
        <div class="amt num ${t.type}">${t.type === "income" ? "+" : "−"}${shownAmount(t.amount, t.amount_base, t.account?.currency).main}${t.account && t.account.currency !== state.base ? `<small>${money(t.amount, t.account.currency)}</small>` : ""}</div>
        <div class="row-actions"><button class="icon-btn" data-cal-edit="${t.id}" aria-label="${T("Изменить")}">✎</button></div></div>`;
    }).join("")}</div>` : `<p style="color:var(--muted)">${T("В этот день операций не было.")}</p>`}
    <button class="btn btn-ghost" id="dayAdd" style="margin-top:12px">${T("+ Добавить операцию на этот день")}</button></div>`;
  $("dayBack").onclick = showMonthView;
  $("dayAdd").onclick = () => { $("calDialog").close(); openTx(); $("txDate").value = key; $("txDate").dispatchEvent(new Event("change")); };
  state.dayItems = page.items;
}
$("calGrid").addEventListener("click", (e) => {
  const b = e.target.closest("[data-day]"); if (!b) return;
  if (state.calDay === b.dataset.day) showMonthView(); else showDay(b.dataset.day);
});
$("dayView").addEventListener("click", (e) => {
  const b = e.target.closest("[data-cal-edit]"); if (!b) return;
  const tx = state.dayItems.find((t) => t.id === Number(b.dataset.calEdit));
  $("calDialog").close(); openTx(tx);
});
$("openCal").onclick = () => { state.calDay = null; $("calDialog").showModal(); loadCalendar().catch((e) => toast(e.message, true)); };
$("calClose").onclick = () => $("calDialog").close();
$("calDialog").addEventListener("click", (e) => { if (e.target === $("calDialog")) $("calDialog").close(); });
$("calPrev").onclick = () => { state.calDay = null; if (--state.month < 1) { state.month = 12; state.year--; } refresh(); };
$("calNext").onclick = () => { state.calDay = null; if (++state.month > 12) { state.month = 1; state.year++; } refresh(); };

$("list").addEventListener("click", (e) => {
  const del = e.target.closest("[data-del]"), ed = e.target.closest("[data-edit]");
  if (del) return deleteTx(Number(del.dataset.del));
  if (ed) openTx(state.items.find((t) => t.id === Number(ed.dataset.edit)));
});
$("list").addEventListener("keydown", (e) => {
  if (e.key !== "Enter" && e.key !== " ") return;
  const ed = e.target.closest(".row[data-edit]"); if (!ed || e.target !== ed) return;
  e.preventDefault(); openTx(state.items.find((t) => t.id === Number(ed.dataset.edit)));
});

document.querySelector(".type-switch").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) setTxType(b.dataset.type); });
$("txCats").addEventListener("click", async (e) => {
  const chip = e.target.closest("[data-cat]");
  if (chip) { const id = Number(chip.dataset.cat); state.txCat = state.txCat === id ? null : id; renderTxCats(); return; }
  if (e.target.closest("#chipNew")) {
    const name = prompt(state.txType === "income" ? T("Название категории дохода") : T("Название категории расхода"));
    if (!name || !name.trim()) return;
    try {
      const c = await api("/categories", { method: "POST", body: JSON.stringify({ name: name.trim(), type: state.txType }) });
      await loadCategories(); state.txCat = c.id; renderTxCats();
    } catch (err) { $("txError").textContent = err.message; }
  }
});
$("txForm").addEventListener("submit", saveTx);
$("txCancel").onclick = () => $("txDialog").close();
$("txDelete").onclick = () => deleteTx(state.editing.id);

document.querySelectorAll(".cat-add").forEach((form) => form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = form.querySelector("input"), name = input.value.trim();
  if (!name) { input.focus(); return; }
  try { await api("/categories", { method: "POST", body: JSON.stringify({ name, type: form.dataset.type }) }); }
  catch (err) { toast(err.message, true); return; }
  input.value = ""; toast(T("Категория добавлена")); await loadCategories(); renderList(); renderBudgets();
}));
$("panel-cats").addEventListener("click", async (e) => {
  const ren = e.target.closest("[data-rename]"), del = e.target.closest("[data-delcat]");
  if (ren) {
    const c = state.categories.find((x) => x.id === Number(ren.dataset.rename));
    const name = prompt(T("Новое название"), c.name);
    if (!name || !name.trim() || name.trim() === c.name) return;
    try { await api(`/categories/${c.id}`, { method: "PATCH", body: JSON.stringify({ name: name.trim() }) }); }
    catch (err) { toast(err.message, true); return; }
    toast(T("Категория переименована")); await loadCategories(); refresh();
  }
  if (del) {
    const c = state.categories.find((x) => x.id === Number(del.dataset.delcat));
    const ok = await confirmBox(`${T("Удалить категорию «{0}»?", c.name)}`, T("Операции из неё останутся, но будут без категории."));
    if (!ok) return;
    try { await api(`/categories/${c.id}`, { method: "DELETE" }); } catch (err) { toast(err.message, true); return; }
    toast(T("Категория удалена")); await loadCategories(); refresh();
  }
});
