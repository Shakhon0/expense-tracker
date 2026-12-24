// Home screen: month switcher, the summary card (left / received / spent) and the trend chart.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Month & hero ---------- */
function monthRange() {
  const last = new Date(state.year, state.month, 0).getDate();
  return [`${state.year}-${pad(state.month)}-01`, `${state.year}-${pad(state.month)}-${pad(last)}`];
}
// Numbers glide from the old value to the new one (skipped when the person prefers less motion).
function countTo(el, to, render, html = false) {
  const from = Number(el.dataset.v ?? to);
  el.dataset.v = to;
  const set = (v) => (html ? (el.innerHTML = render(v)) : (el.textContent = render(v)));
  if (from === to || matchMedia("(prefers-reduced-motion: reduce)").matches) return set(to);
  const start = performance.now(), dur = 550;
  cancelAnimationFrame(el._raf);
  const step = (now) => {
    const k = Math.min(1, (now - start) / dur), e = 1 - Math.pow(1 - k, 3);
    const v = from + (to - from) * e;
    set(k < 1 ? Math.round(v * 100) / 100 : to);
    if (k < 1) el._raf = requestAnimationFrame(step);
  };
  el._raf = requestAnimationFrame(step);
}
function confetti() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const box = document.createElement("div"); box.className = "confetti"; box.setAttribute("aria-hidden", "true");
  const colors = ["#2F3DB8", "#6F7DFF", "#13805A", "#3DD195", "#F5B700", "#FF6F86"];
  for (let i = 0; i < 70; i++) {
    const c = document.createElement("i");
    c.style.left = Math.random() * 100 + "vw";
    c.style.background = colors[i % colors.length];
    c.style.setProperty("--x", (Math.random() * 160 - 80) + "px");
    c.style.setProperty("--r", (Math.random() * 900 - 450) + "deg");
    c.style.setProperty("--d", (1.1 + Math.random() * 0.9) + "s");
    c.style.animationDelay = Math.random() * 0.25 + "s";
    box.append(c);
  }
  document.body.append(box);
  setTimeout(() => box.remove(), 2600);
}

// A folded block remembers on this device whether the person left it open.
function keepOpen(details, key) {
  details.open = store.get(key) === "1";
  details.ontoggle = () => (details.open ? store.set(key, "1") : store.del(key));
}

async function loadHero() {
  $("monthLabel").innerHTML = `<span class="m-full">${MONTHS[state.month - 1]}</span><span class="m-short">${MONTHS_SHORT[state.month - 1].replace(/^./, (c) => c.toUpperCase())}</span> ${state.year}`;
  const m = await api(`/stats/monthly?year=${state.year}&month=${state.month}`);
  state.monthStats = m;
  const bal = Number(m.balance);
  $("heroLabel").textContent = bal >= 0 ? `${T("Осталось за {0}", MONTHS_IN[state.month - 1])}` : `${T("Перерасход за {0}", MONTHS_IN[state.month - 1])}`;
  countTo($("heroBalance"), bal, (v) => `${v < 0 ? "−" : ""}${fmt.format(Math.abs(v))}<small>${CUR[state.base]}</small>`, true);
  countTo($("heroIncome"), Number(m.income), (v) => money(v));
  countTo($("heroExpense"), Number(m.expense), (v) => money(v));
  // operations whose ČNB rate isn't known yet are left out of the totals — say so instead of guessing
  $("heroWarn").hidden = !m.not_converted;
  if (m.not_converted) $("heroWarn").textContent = T("Без курса ЧНБ пока: {0} — они не вошли в итоги и пересчитаются сами, когда курс появится", m.not_converted);

  const cats = m.expenses_by_category;
  if (!cats.length) {
    $("spend").innerHTML = `<p class="spend-empty">${T("Расходов в этом месяце пока нет — здесь появится, на что уходят деньги.")}</p>`;
  } else {
    $("spend").innerHTML =
      `<div class="spend-bar" role="img" aria-label="${T("Расходы по категориям")}">${cats.map((c) => `<i style="flex-basis:${c.percent}%;background:${catColor(c.category_id)}" title="${esc(c.category_name)}: ${money(c.total)}"></i>`).join("")}</div>
       <details class="spend-more" id="spendMore"><summary>${T("По категориям")}</summary>
         <div class="spend-legend">${cats.map((c) => `<span><i style="background:${catColor(c.category_id)}"></i>${esc(c.category_name)}<b class="num">${money(c.total)}</b><small class="num">${Math.round(c.percent)}%</small></span>`).join("")}</div></details>`;
    keepOpen($("spendMore"), "md_open_cats");
  }

  // analytics facts
  $("fCount").textContent = m.transactions_count;
  $("fAvg").textContent = money(m.daily_avg_expense);
  $("fTop").textContent = cats.length ? cats[0].category_name : "—";
  $("catHint").textContent = `${T("На что ушли деньги в {0}", MONTHS_PREP[state.month - 1])}`;
  $("monthViewTitle").textContent = `${T("Итоги: {0} {1}", MONTHS_IN[state.month - 1], state.year)}`;
  $("catBreakdown").innerHTML = cats.length
    ? cats.map((c) => `<div class="cat-line"><div class="cat-line-top"><span>${esc(c.category_name)}</span><span class="num">${money(c.total)} · ${pct(c.percent)}</span></div><div class="track"><i style="width:${c.percent}%;background:${catColor(c.category_id)}"></i></div></div>`).join("")
    : `<p class="hint">${T("В этом месяце расходов не было.")}</p>`;
}

async function loadTrend() {
  const data = await api(`/stats/trend?months=6`);
  const max = Math.max(1, ...data.flatMap((d) => [Number(d.income), Number(d.expense)]));
  const W = 520, H = 230, top = 26, bottom = 34, left = 64, colW = (W - left) / data.length, bw = Math.min(26, colW / 3.2);
  const y = (v) => top + (H - top - bottom) * (1 - v / max);
  const bars = data.map((d, i) => {
    const cx = left + colW * i + colW / 2, [yy, mm] = d.month.split("-").map(Number);
    const inc = Number(d.income), exp = Number(d.expense);
    return `
      <rect x="${cx - bw - 2}" y="${y(inc)}" width="${bw}" height="${H - bottom - y(inc)}" rx="5" fill="var(--income)"><title>${T("Доходы: {0}", money(inc))}</title></rect>
      <rect x="${cx + 2}" y="${y(exp)}" width="${bw}" height="${H - bottom - y(exp)}" rx="5" fill="var(--expense)"><title>${T("Расходы: {0}", money(exp))}</title></rect>
      <text x="${cx}" y="${H - 10}" text-anchor="middle" font-size="13" fill="var(--muted)">${MONTHS_SHORT[mm - 1]}</text>`;
  }).join("");
  const grid = [0.5, 1].map((k) => `<line x1="${left}" x2="${W}" y1="${y(max * k)}" y2="${y(max * k)}" stroke="var(--line)" stroke-dasharray="3 4"/><text x="0" y="${y(max * k) + 4}" font-size="12" fill="var(--muted)">${fmt.format(Math.round(max * k))} ${CUR[state.base]}</text>`).join("");
  $("trend").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${T("График доходов и расходов по месяцам")}">${grid}<line x1="${left}" x2="${W}" y1="${H - bottom}" y2="${H - bottom}" stroke="var(--line)"/>${bars}</svg>`;
}
