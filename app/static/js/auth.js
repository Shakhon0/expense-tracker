// Sign in, sign up, password reset and sign out.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Auth ---------- */
let authMode = "login", resetToken = null, authCfg = { password_reset_email: false };
const DEMO_EMAIL = /@demo\.invalid$/;
const isDemo = () => DEMO_EMAIL.test(store.get(EMAIL_KEY) || "");
fetch("/auth/config").then((r) => r.json()).then((c) => { authCfg = c; if (!$("authScreen").hidden) renderAuth(); }).catch(() => {});

function authShell(inner) {
  return `<div class="auth-card">
      <div class="auth-brand"><img class="brand-mark" src="/static/icons/icon-192.png" alt="">${T("Мои деньги")}</div>
      <p class="auth-lead">${T("Доходы, расходы, счета, бюджеты и цели — в одном месте.")}</p>
      ${inner}
      <div class="auth-lang"><button type="button" class="lang-btn" id="authLangBtn" aria-label="${T("Язык")}: ${esc(LANGS[LANG].name)}">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.3 2.4 3.5 5.2 3.5 8.5s-1.2 6.1-3.5 8.5c-2.3-2.4-3.5-5.2-3.5-8.5s1.2-6.1 3.5-8.5z"/></svg>
        <span>${esc(LANGS[LANG].name)}</span></button></div>
      <p class="auth-privacy"><a href="/privacy?lang=${LANG}" target="_blank" rel="noopener">${T("Как мы храним ваши данные")}</a></p>
    </div>`;
}
function renderAuth(message = "") {
  const emailValue = esc(store.get(EMAIL_KEY) || "");
  if (authMode === "forgot") {
    $("authScreen").innerHTML = authShell(`
      <form class="auth-box" id="authForm" novalidate>
        <h2>${T("Восстановление пароля")}</h2>
        <p class="lead">${T("Введите email аккаунта — пришлём ссылку, по которой можно задать новый пароль.")}</p>
        <div class="form-row"><label for="authEmail">Email</label>
          <input id="authEmail" type="email" autocomplete="email" inputmode="email" value="${emailValue}"></div>
        <div class="form-error" id="authError" role="alert">${esc(message)}</div>
        <button class="btn btn-primary" id="authSubmit">${T("Отправить ссылку")}</button>
        <div class="auth-links"><button type="button" class="link-btn" data-goto-auth="login">${T("← Назад ко входу")}</button></div>
      </form>`);
  } else if (authMode === "forgot-sent") {
    $("authScreen").innerHTML = authShell(`
      <div class="auth-box">
        <h2>${T("Проверьте почту")}</h2>
        <div class="auth-done">${T("Если этот адрес зарегистрирован, мы отправили на него письмо со ссылкой. Она действует 1 час.")}</div>
        <p class="lead">${T("Письма нет через пару минут? Загляните в папку «Спам» или запросите ссылку ещё раз.")}</p>
        <div class="auth-links"><button type="button" class="link-btn" data-goto-auth="login">${T("← Назад ко входу")}</button>
          <button type="button" class="link-btn" data-goto-auth="forgot">${T("Отправить ещё раз")}</button></div>
      </div>`);
  } else if (authMode === "reset") {
    $("authScreen").innerHTML = authShell(`
      <form class="auth-box" id="authForm" novalidate>
        <h2>${T("Новый пароль")}</h2>
        <p class="lead">${T("Придумайте новый пароль — после сохранения вы сразу войдёте.")}</p>
        <div class="form-row"><label for="authPass">${T("Новый пароль (минимум 8 символов)")}</label>
          <input id="authPass" type="password" autocomplete="new-password" minlength="8"></div>
        <div class="form-row"><label for="authPass2">${T("Повторите пароль")}</label>
          <input id="authPass2" type="password" autocomplete="new-password" minlength="8"></div>
        <div class="form-error" id="authError" role="alert">${esc(message)}</div>
        <button class="btn btn-primary" id="authSubmit">${T("Сохранить пароль")}</button>
        <div class="auth-links"><button type="button" class="link-btn" data-goto-auth="login">${T("← Назад ко входу")}</button></div>
      </form>`);
  } else {
    $("authScreen").innerHTML = authShell(`
      <form class="auth-box" id="authForm" novalidate>
        <div class="seg" role="group" aria-label="${T("Вход или регистрация")}">
          <button type="button" data-auth="login" aria-pressed="${authMode === "login"}">${T("Вход")}</button>
          <button type="button" data-auth="register" aria-pressed="${authMode === "register"}">${T("Регистрация")}</button>
        </div>
        <div class="form-row"><label for="authEmail">Email</label>
          <input id="authEmail" type="email" autocomplete="email" inputmode="email" required value="${emailValue}"></div>
        <div class="form-row"><label for="authPass">${T("Пароль{0}", authMode === "register" ? T(" (минимум 8 символов)") : "")}</label>
          <input id="authPass" type="password" autocomplete="${authMode === "register" ? "new-password" : "current-password"}" required minlength="8"></div>
        <div class="form-error" id="authError" role="alert">${esc(message)}</div>
        <button class="btn btn-primary" id="authSubmit">${authMode === "register" ? T("Создать аккаунт") : T("Войти")}</button>
        ${authMode === "login" && authCfg.password_reset_email ? `<div class="auth-links"><button type="button" class="link-btn" data-goto-auth="forgot">${T("Забыли пароль?")}</button></div>` : ""}
        ${authMode === "register" ? `<p class="auth-note">${T("Если вы уже вели учёт до появления аккаунтов, эти записи перейдут в первый созданный аккаунт.")}</p>` : ""}
      </form>
      <div class="auth-demo"><button type="button" class="btn btn-ghost" id="demoBtn">${T("Посмотреть демо")}</button>
        <p>${T("Без регистрации, данные выдуманные")}</p></div>`);
    $("demoBtn").onclick = startDemo;
    $("authScreen").querySelector(".seg").onclick = (e) => {
      const b = e.target.closest("[data-auth]"); if (!b) return;
      authMode = b.dataset.auth; renderAuth();
    };
  }
  $("authScreen").querySelectorAll("[data-goto-auth]").forEach((b) => b.onclick = () => { authMode = b.dataset.gotoAuth; renderAuth(); });
  $("authLangBtn").onclick = () => $("langDialog").showModal();
  const form = $("authForm");
  if (form) form.onsubmit = submitAuth;
  setTimeout(() => {
    const first = authMode === "reset" ? $("authPass") : ($("authEmail")?.value && $("authPass") ? $("authPass") : $("authEmail"));
    first?.focus();
  }, 30);
}
// A throwaway account with made-up data (POST /auth/demo): nothing to fill in.
async function startDemo() {
  const b = $("demoBtn"); if (b) b.disabled = true;
  try {
    const r = await api("/auth/demo", { method: "POST", body: JSON.stringify({ lang: LANG }) });
    store.set(TOKEN_KEY, r.access_token); store.set(EMAIL_KEY, r.email);
    startApp();
  } catch (ex) { renderAuth(ex.message); }
}
// The demo has no password, so there is nothing to change or confirm deletion with; it deletes itself.
function renderDemo() {
  const on = isDemo();
  $("demoBar").hidden = !on;
  [$("changePwBtn"), $("deleteAccBtn"), ...document.querySelectorAll('[data-more="pw"], [data-more="delete"]')].forEach((b) => (b.hidden = on));
}
$("demoSignUp").onclick = () => { logout(); authMode = "register"; renderAuth(); };
async function submitAuth(e) {
  e.preventDefault();
  const err = (t) => ($("authError").textContent = t);
  $("authSubmit").disabled = true;
  try {
    if (authMode === "forgot") {
      const email = $("authEmail").value.trim();
      if (!email) return err(T("Введите email"));
      await api("/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) });
      store.set(EMAIL_KEY, email);
      authMode = "forgot-sent"; renderAuth(); return;
    }
    if (authMode === "reset") {
      const p1 = $("authPass").value, p2 = $("authPass2").value;
      if (p1.length < 8) return err(T("Пароль должен быть не короче 8 символов"));
      if (p1 !== p2) return err(T("Пароли не совпадают"));
      const r = await api("/auth/reset-password", { method: "POST", body: JSON.stringify({ token: resetToken, password: p1 }) });
      resetToken = null;
      store.set(TOKEN_KEY, r.access_token); store.set(EMAIL_KEY, r.email);
      authMode = "login"; startApp(T("Пароль изменён — вы вошли")); return;
    }
    const email = $("authEmail").value.trim(), password = $("authPass").value;
    if (!email || !password) return err(T("Введите email и пароль"));
    const r = await api(`/auth/${authMode}`, { method: "POST", body: JSON.stringify({ email, password, lang: LANG }) });
    store.set(TOKEN_KEY, r.access_token); store.set(EMAIL_KEY, r.email);
    startApp(authMode === "register" ? T("Аккаунт создан") : "", authMode === "register");
  } catch (ex) { err(ex.message); }
  finally { const b = $("authSubmit"); if (b) b.disabled = false; }
}
function logout(message = "") {
  store.del(TOKEN_KEY);
  if (isDemo()) store.del(EMAIL_KEY); // nobody logs in to a demo again
  $("app").hidden = true; $("authScreen").hidden = false;
  authMode = "login"; renderAuth(message);
}
$("accountBtn").onclick = (e) => {
  e.stopPropagation();
  const menu = $("accountMenu"); menu.hidden = !menu.hidden;
  $("accountBtn").setAttribute("aria-expanded", String(!menu.hidden));
};
document.addEventListener("click", (e) => { if (!e.target.closest(".account")) $("accountMenu").hidden = true; });
$("logoutBtn").onclick = () => logout();
