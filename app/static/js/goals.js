// Savings goals: target, deadline, putting money aside.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Savings goals ---------- */
async function loadGoals() {
  state.goals = await api("/goals?include_archived=true");
  const active = state.goals.filter((g) => !g.archived), archived = state.goals.filter((g) => g.archived);
  if (!state.goals.length) {
    $("goalsBox").innerHTML = `<div class="empty"><h3>${T("Целей пока нет")}</h3><p>${T("Отметьте, на что копите — ноутбук, поездку, подушку безопасности. Приложение покажет прогресс и сколько откладывать в месяц.")}</p><button class="btn btn-primary" id="emptyGoal">${T("+ Цель")}</button></div>`;
    $("emptyGoal").onclick = () => openGoal();
    return;
  }
  const card = (g) => {
    const deadline = g.target_date ? (g.months_left === 0 && !g.reached ? `${T("срок прошёл ({0})", niceDate(g.target_date))}` : T("до {0}", dayMonth(new Date(g.target_date + "T00:00:00"), new Date(g.target_date).getFullYear() !== new Date().getFullYear()))) : T("без срока");
    const plan = g.reached ? `<b>${T("Цель достигнута 🎉")}</b>` : g.monthly_needed != null && g.months_left ? T("Откладывайте <b>{0}</b> в месяц", money(g.monthly_needed, g.currency)) : T("Осталось <b>{0}</b>", money(g.remaining, g.currency));
    return `<div class="goal ${g.reached ? "reached" : ""}">
      <div class="goal-top"><span class="name">${esc(g.name)}${g.archived ? `<span class="pill">${T("архив")}</span>` : ""}</span>
        <span class="nums"><b class="num">${money(g.saved, g.currency)}</b> ${T("из {0}", money(g.target_amount, g.currency))}</span></div>
      <div class="track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.min(100, Math.round(g.percent))}" aria-label="${esc(g.name)}"><i style="width:${Math.min(100, g.percent)}%"></i></div>
      <div class="goal-note"><span>${plan}</span><span>${Math.round(g.percent)}% · ${deadline}</span></div>
      <div class="goal-actions">
        ${g.archived ? "" : `<button class="btn btn-primary" data-goal-add="${g.id}">${T("Отложить")}</button>`}
        <button class="btn btn-ghost" data-goal-edit="${g.id}">${T("Изменить")}</button>
        ${g.reached && !g.archived ? `<button class="btn btn-ghost" data-goal-archive="${g.id}">${T("В архив")}</button>` : ""}
        ${g.archived ? `<button class="btn btn-ghost" data-goal-unarchive="${g.id}">${T("Вернуть")}</button>` : ""}
      </div>
      ${g.contributions.length ? `<details><summary class="link-btn" style="list-style:none;cursor:pointer;padding-top:10px">${T("История ({0})", g.contributions.length)}</summary><ul class="goal-history">${g.contributions.slice(0, 20).map((c) => `
        <li><span>${niceDate(c.date)}${c.note ? " · " + esc(c.note) : ""}</span><span><b class="num ${Number(c.amount) > 0 ? "plus" : ""}">${Number(c.amount) > 0 ? "+" : "−"}${money(Math.abs(c.amount), g.currency)}</b>
        <button class="icon-btn" data-contrib-del="${g.id}:${c.id}" aria-label="${T("Удалить запись")}">✕</button></span></li>`).join("")}</ul></details>` : ""}
    </div>`;
  };
  $("goalsBox").innerHTML = active.map(card).join("") + (archived.length ? `<h3 class="section-title"><span>${T("Архив")}</span></h3>` + archived.map(card).join("") : "");
}
let goalEditing = null, contribGoal = null, contribSign = 1;
function openGoal(g = null) {
  goalEditing = g;
  $("goalTitle").textContent = g ? T("Изменить цель") : T("Новая цель");
  $("goalName").value = g?.name ?? "";
  $("goalTarget").value = g ? String(Number(g.target_amount)).replace(".", ",") : "";
  $("goalCur").value = g?.currency ?? state.base; $("goalCur").disabled = !!g;
  $("goalDate").value = g?.target_date ?? "";
  $("goalSaved").value = ""; $("goalSavedRow").hidden = !!g;
  $("goalError").textContent = ""; $("goalRemove").hidden = !g;
  $("goalDialog").showModal(); setTimeout(() => $("goalName").focus(), 30);
}
$("addGoal").onclick = () => openGoal();
$("goalCancel").onclick = () => $("goalDialog").close();
$("goalForm").onsubmit = async (e) => {
  e.preventDefault();
  const name = $("goalName").value.trim(), target = parseAmount($("goalTarget").value);
  if (!name) return ($("goalError").textContent = T("Напишите, на что копите"));
  if (!(target > 0)) return ($("goalError").textContent = T("Сколько нужно — сумма больше нуля"));
  const body = { name, target_amount: target.toFixed(2), target_date: $("goalDate").value || null };
  if (!goalEditing) {
    body.currency = $("goalCur").value;
    const saved = parseAmount($("goalSaved").value);
    if ($("goalSaved").value.trim()) { if (!(saved > 0)) return ($("goalError").textContent = T("«Уже отложено» — сумма больше нуля")); body.saved = saved.toFixed(2); }
  }
  try {
    if (goalEditing) await api(`/goals/${goalEditing.id}`, { method: "PATCH", body: JSON.stringify(body) });
    else await api("/goals", { method: "POST", body: JSON.stringify(body) });
  } catch (err) { $("goalError").textContent = err.message; return; }
  $("goalDialog").close(); toast(goalEditing ? T("Цель сохранена") : T("Цель создана")); loadGoals();
};
$("goalRemove").onclick = async () => {
  const g = goalEditing;
  if (!(await confirmBox(T("Удалить цель?"), `${T("«{0}» и вся её история исчезнут. Если цель достигнута, лучше убрать её в архив.", g.name)}`))) return;
  try { await api(`/goals/${g.id}`, { method: "DELETE" }); } catch (err) { $("goalError").textContent = err.message; return; }
  $("goalDialog").close(); toast(T("Цель удалена")); loadGoals();
};
function setContribSign(sign) {
  contribSign = sign;
  $("contribSwitch").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", Number(b.dataset.sign) === sign));
}
$("contribSwitch").onclick = (e) => { const b = e.target.closest("[data-sign]"); if (b) setContribSign(Number(b.dataset.sign)); };
$("goalsBox").addEventListener("click", async (e) => {
  const add = e.target.closest("[data-goal-add]"), ed = e.target.closest("[data-goal-edit]");
  const arch = e.target.closest("[data-goal-archive]"), unarch = e.target.closest("[data-goal-unarchive]"), cdel = e.target.closest("[data-contrib-del]");
  const find = (id) => state.goals.find((g) => g.id === Number(id));
  if (add) {
    contribGoal = find(add.dataset.goalAdd);
    $("contribTitle").textContent = contribGoal.name;
    $("contribCur").textContent = CUR[contribGoal.currency];
    $("contribAmount").value = contribGoal.monthly_needed && Number(contribGoal.monthly_needed) > 0 ? String(Number(contribGoal.monthly_needed)) : "";
    $("contribNote").value = ""; $("contribError").textContent = "";
    setContribSign(1);
    $("contribDialog").showModal(); setTimeout(() => { $("contribAmount").focus(); $("contribAmount").select(); }, 30);
  }
  if (ed) openGoal(find(ed.dataset.goalEdit));
  if (arch || unarch) {
    const g = find((arch || unarch).dataset.goalArchive || (arch || unarch).dataset.goalUnarchive);
    try { await api(`/goals/${g.id}`, { method: "PATCH", body: JSON.stringify({ archived: !!arch }) }); } catch (err) { toast(err.message, true); return; }
    loadGoals();
  }
  if (cdel) {
    const [gid, cid] = cdel.dataset.contribDel.split(":");
    try { await api(`/goals/${gid}/contributions/${cid}`, { method: "DELETE" }); } catch (err) { toast(err.message, true); return; }
    toast(T("Запись удалена")); loadGoals();
  }
});
$("contribCancel").onclick = () => $("contribDialog").close();
$("contribForm").onsubmit = async (e) => {
  e.preventDefault();
  const amount = parseAmount($("contribAmount").value);
  if (!(amount > 0)) return ($("contribError").textContent = T("Введите сумму больше нуля"));
  let g;
  try {
    g = await api(`/goals/${contribGoal.id}/contributions`, { method: "POST", body: JSON.stringify({ amount: (contribSign * amount).toFixed(2), note: $("contribNote").value.trim() || null }) });
  } catch (err) { $("contribError").textContent = err.message; return; }
  $("contribDialog").close();
  if (g.reached) confetti();
  toast(g.reached ? `${T("«{0}»: цель достигнута 🎉", g.name)}` : `${T("Отложено {0} из {1}", money(g.saved, g.currency), money(g.target_amount, g.currency))}`);
  loadGoals();
};
