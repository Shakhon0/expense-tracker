// Settings dialogs (language, main currency, password, delete account), app start-up and the service worker.
// Loaded by index.html in order; all files share one global scope (no build step).
// ---------------------------------------------------------------- currencies and language pickers
$("accCur").innerHTML = CURRENCY_CODES.map((c) => `<option value="${c}">${esc(curLabel(c))}</option>`).join("");
$("goalCur").innerHTML = CURRENCY_CODES.map((c) => `<option value="${c}">${esc(curLabel(c))}</option>`).join("");
$("baseChoices").innerHTML = CURRENCY_CODES.map((c) => `<button type="button" class="chip" data-base="${c}">${esc(curLabel(c))}</button>`).join("");
$("langChoices").innerHTML = Object.entries(LANGS).map(([code, l]) =>
  `<button type="button" class="chip" data-lang="${code}" lang="${code}" aria-pressed="${code === LANG}">${esc(l.name)}</button>`).join("");
$("langChoices").onclick = (e) => { const b = e.target.closest("[data-lang]"); if (b && b.dataset.lang !== LANG) setLang(b.dataset.lang); };
$("langClose").onclick = () => $("langDialog").close();

$("baseCurBtn").onclick = () => {
  $("accountMenu").hidden = true;
  $("baseError").textContent = "";
  $("baseChoices").querySelectorAll("[data-base]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.base === state.base));
  $("baseDialog").showModal();
};
$("baseClose").onclick = () => $("baseDialog").close();
$("baseChoices").onclick = async (e) => {
  const b = e.target.closest("[data-base]"); if (!b || b.dataset.base === state.base) return;
  $("baseChoices").querySelectorAll("button").forEach((x) => (x.disabled = true));
  $("baseError").textContent = T("Пересчитываю операции…");
  try {
    const r = await api("/auth/settings", { method: "PATCH", body: JSON.stringify({ base_currency: b.dataset.base }) });
    state.base = r.base_currency;
    $("baseDialog").close();
    toast(`${T("Основная валюта: {0}{1}", curName(state.base), r.not_converted ? ` ${T("(ещё {0} операций ждут курса)", r.not_converted)}` : "")}`);
    await loadAccounts(); refresh();
  } catch (ex) { $("baseError").textContent = ex.message; }
  finally { $("baseChoices").querySelectorAll("button").forEach((x) => (x.disabled = false)); }
};

$("deleteAccBtn").onclick = () => {
  $("accountMenu").hidden = true;
  $("delAccPass").value = ""; $("delAccError").textContent = "";
  $("delAccDialog").showModal(); setTimeout(() => $("delAccPass").focus(), 30);
};
$("delAccCancel").onclick = () => $("delAccDialog").close();
$("delAccForm").onsubmit = async (e) => {
  e.preventDefault();
  const password = $("delAccPass").value;
  if (!password) return ($("delAccError").textContent = T("Введите пароль"));
  $("delAccSave").disabled = true;
  try {
    await api("/auth/me", { method: "DELETE", body: JSON.stringify({ password }) });
  } catch (ex) { $("delAccError").textContent = ex.message; return; }
  finally { $("delAccSave").disabled = false; }
  $("delAccDialog").close();
  store.del(EMAIL_KEY);
  logout(T("Аккаунт и все данные удалены"));
};

$("changePwBtn").onclick = () => {
  $("accountMenu").hidden = true;
  ["pwCurrent", "pwNew", "pwNew2"].forEach((id) => ($(id).value = ""));
  $("pwError").textContent = "";
  $("pwDialog").showModal(); setTimeout(() => $("pwCurrent").focus(), 30);
};
$("pwCancel").onclick = () => $("pwDialog").close();
$("pwForm").onsubmit = async (e) => {
  e.preventDefault();
  const cur = $("pwCurrent").value, p1 = $("pwNew").value, p2 = $("pwNew2").value;
  if (!cur) return ($("pwError").textContent = T("Введите текущий пароль"));
  if (p1.length < 8) return ($("pwError").textContent = T("Новый пароль должен быть не короче 8 символов"));
  if (p1 !== p2) return ($("pwError").textContent = T("Новые пароли не совпадают"));
  try {
    const r = await api("/auth/change-password", { method: "POST", body: JSON.stringify({ current_password: cur, new_password: p1 }) });
    store.set(TOKEN_KEY, r.access_token);
    $("pwDialog").close(); toast(T("Пароль изменён"));
  } catch (ex) { $("pwError").textContent = ex.message; }
};

async function startApp(greeting = "", isNew = false) {
  const email = isDemo() ? T("Демо") : store.get(EMAIL_KEY) || "";
  renderDemo();
  $("accountBtn").textContent = (email[0] || "?").toUpperCase();
  $("accountEmail").textContent = email;
  $("authScreen").hidden = true; $("app").hidden = false;
  if (greeting) toast(greeting);
  // the server writes exports, import errors and notifications in this language
  api("/auth/settings", { method: "PATCH", body: JSON.stringify({ lang: LANG }) }).catch(() => {});
  loadAssistant(); // in parallel: shows the assistant's buttons as soon as the server answers
  try { await Promise.all([loadCategories(), loadAccounts()]); } catch (e) { if (store.get(TOKEN_KEY)) toast(T("Сервер не отвечает. Проверьте, что он запущен."), true); return; }
  if (isNew && !state.categories.length) {
    // a new account starts with a ready set of categories; they can be renamed or deleted later
    await createDefaultCats();
    try { await loadCategories(); } catch {}
  }
  if (isNew && LANG !== "ru") {
    // the server names the first account in Russian; give it a name in the user's language
    const first = state.allAccounts.find((a) => a.name === "Основной");
    if (first) { try { await api(`/accounts/${first.id}`, { method: "PATCH", body: JSON.stringify({ name: T("Основной") }) }); await loadAccounts(); } catch {} }
  }
  try {
    const { created } = await api("/recurring/apply", { method: "POST" });
    if (created) toast(`${T("Добавлено регулярных платежей: {0}", created)}`);
  } catch {}
  refresh();
  if (location.hash === "#budgets") { showTab("budgets"); history.replaceState(null, "", location.pathname); }
  runGo();
  if (push.supported) refreshPushState().then(() => { if (state.budgets) renderBudgets(); renderOnboarding(); });
}

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
function openResetFromHash() {
  const m = location.hash.match(/^#reset=([\w-]+)/);
  if (!m) return false;
  resetToken = m[1];
  history.replaceState(null, "", location.pathname); // don't keep the token in the address bar
  store.del(TOKEN_KEY);
  $("app").hidden = true; $("authScreen").hidden = false;
  authMode = "reset"; renderAuth();
  return true;
}
window.addEventListener("hashchange", openResetFromHash);
if (!openResetFromHash()) {
  const link = new URLSearchParams(location.search), wantsDemo = link.has("demo");
  if (wantsDemo || link.has("lang")) history.replaceState(null, "", location.pathname); // a reload must not start another demo
  if (store.get(TOKEN_KEY)) startApp(); else { $("authScreen").hidden = false; renderAuth(); if (wantsDemo) startDemo(); }
}
