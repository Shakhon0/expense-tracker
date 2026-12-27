// Export to Excel / CSV and import from CSV.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Export / import ---------- */
let exportPeriod = "month", importBody = null;
function exportParams() {
  if (exportPeriod === "month") { const [f, t] = monthRange(); return `?date_from=${f}&date_to=${t}`; }
  if (exportPeriod === "year") return `?date_from=${state.year}-01-01&date_to=${state.year}-12-31`;
  return "";
}
$("dataBtn").onclick = () => {
  $("accountMenu").hidden = true;
  $("xpMonth").textContent = MONTHS[state.month - 1];
  $("xpYear").textContent = String(state.year);
  $("importPreview").innerHTML = ""; $("importFile").value = ""; importBody = null;
  $("dataDialog").showModal();
};
$("dataClose").onclick = () => $("dataDialog").close();
$("dataDialog").querySelector(".data-period").onclick = (e) => {
  const b = e.target.closest("[data-xp]"); if (!b) return;
  exportPeriod = b.dataset.xp;
  $("dataDialog").querySelectorAll("[data-xp]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
};
$("dataDialog").querySelectorAll("[data-dl]").forEach((b) => b.onclick = async () => {
  b.disabled = true;
  try {
    const res = await fetch(`/export/transactions.${b.dataset.dl}${exportParams()}`, { headers: { Authorization: "Bearer " + store.get(TOKEN_KEY) } });
    if (res.status === 401) return logout(T("Сессия закончилась — войдите снова"));
    if (!res.ok) throw new Error();
    const name = (res.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || `moi-dengi.${b.dataset.dl}`;
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    toast(T("Файл скачан"));
  } catch { toast(T("Не удалось скачать файл"), true); }
  finally { b.disabled = false; }
});
function plural(n, one, few, many) {
  // one/few/many are already translated; Russian and Czech have three forms
  if (LANG === "cs") return n === 1 ? one : n >= 2 && n <= 4 ? few : many;
  if (LANG !== "ru") return new Intl.PluralRules(LOCALE).select(n) === "one" ? one : many;
  const m10 = n % 10, m100 = n % 100;
  return m10 === 1 && m100 !== 11 ? one : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? few : many;
}
async function sendImport(dryRun) {
  return api(`/import/transactions${dryRun ? "?dry_run=true" : ""}`, { method: "POST", body: importBody, headers: { "Content-Type": "text/csv" } });
}
function importSummary(r) {
  const parts = [`${r.dry_run ? T("Будет добавлено") : T("Добавлено")}: <b>${r.imported} ${plural(r.imported, T("операция"), T("операции"), T("операций"))}</b>`];
  if (r.duplicates) parts.push(`${T("Уже есть в учёте, {0}: {1}", r.dry_run ? T("пропустим") : T("пропущено"), r.duplicates)}`);
  if (r.created_categories.length) parts.push(`${T("Новые категории: {0}", r.created_categories.map(esc).join(", "))}`);
  let html = parts.join("<br>");
  if (r.error_count) {
    html += `<br>${r.dry_run ? T("Не загрузим строки с ошибками") : T("Не загружено строк с ошибками")}: ${r.error_count}<ul>` +
      r.errors.slice(0, 5).map((e) => `<li>${T("строка {0}: {1}", e.row, esc(e.error))}</li>`).join("") +
      (r.error_count > 5 ? `<li>${T("и ещё {0}", r.error_count - 5)}</li>` : "") + "</ul>";
  }
  return html;
}
$("importFile").onchange = async (e) => {
  const file = e.target.files[0]; if (!file) return;
  const box = $("importPreview");
  if (file.size > 2 * 1024 * 1024) { box.innerHTML = `<div class="import-result">${T("Файл больше 2 МБ — разделите его на части.")}</div>`; return; }
  importBody = await file.arrayBuffer();
  box.innerHTML = `<div class="import-result">${T("Проверяю файл…")}</div>`;
  try {
    const r = await sendImport(true);
    box.innerHTML = `<div class="import-result">${importSummary(r)}` +
      (r.imported ? `<br><button type="button" class="btn btn-primary" id="importGo">${T("Загрузить {0} {1}", r.imported, plural(r.imported, T("операцию"), T("операции"), T("операций")))}</button>` : "") + `</div>`;
    if (r.imported) $("importGo").onclick = async () => {
      $("importGo").disabled = true;
      try {
        const done = await sendImport(false);
        box.innerHTML = `<div class="import-result">${importSummary(done)}</div>`;
        importBody = null; $("importFile").value = "";
        await loadCategories(); refresh();
        toast(`${T("Загружено: {0}", done.imported)}`);
      } catch (ex) { box.innerHTML = `<div class="import-result">${esc(ex.message)}</div>`; }
    };
  } catch (ex) { box.innerHTML = `<div class="import-result">${esc(ex.message)}</div>`; }
};
