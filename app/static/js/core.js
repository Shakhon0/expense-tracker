// Shared helpers: language-aware dates and money, app state, the API client, toasts and confirm dialogs.
// Loaded by index.html in order; all files share one global scope (no build step).
i18nStatic(); // static page text into the chosen language (see /static/i18n/i18n.js)
document.querySelectorAll("a[data-privacy]").forEach((a) => { a.href = "/privacy?lang=" + LANG; });
// Month and weekday names come from the browser (Intl) in the chosen language.
const _mdate = (m) => new Date(2026, m, 15);
const cap = (x) => x.charAt(0).toLocaleUpperCase(LOCALE) + x.slice(1);
const MONTHS = Array.from({ length: 12 }, (_, m) => cap(new Intl.DateTimeFormat(LOCALE, { month: "long" }).format(_mdate(m))));
// how a month reads inside a sentence ("за декабрь", "for December")
const MONTHS_IN = Array.from({ length: 12 }, (_, m) => { const x = new Intl.DateTimeFormat(LOCALE, { month: "long" }).format(_mdate(m)); return LANG === "en" ? cap(x) : x; });
// Russian needs the prepositional case ("в декабре"); other languages use the plain name
const MONTHS_PREP = LANG === "ru" ? ["январе","феврале","марте","апреле","мае","июне","июле","августе","сентябре","октябре","ноябре","декабре"] : MONTHS_IN;
const MONTHS_SHORT = Array.from({ length: 12 }, (_, m) => new Intl.DateTimeFormat(LOCALE, { month: "short" }).format(_mdate(m)).replace(/\.$/, ""));
const dayMonth = (d, withYear) => new Intl.DateTimeFormat(LOCALE, { day: "numeric", month: "long", ...(withYear ? { year: "numeric" } : {}) }).format(d);
const dayMonthWeekday = (d) => new Intl.DateTimeFormat(LOCALE, { weekday: "long", day: "numeric", month: "long" }).format(d);
const PALETTE = ["#5B6CFF","#F2A541","#2BB3A3","#E0607E","#8E6CD9","#4FA3E0","#9BBF4A","#D9824B","#C05FB0","#6D8299"];
const DEFAULT_CATS = {
  expense: [T("Еда и продукты"),T("Жильё"),T("Транспорт"),T("Связь и интернет"),T("Развлечения"),T("Одежда"),T("Здоровье"),T("Учёба")],
  income: [T("Зарплата"),T("Подработка"),T("Подарки")],
};

const state = {
  year: new Date().getFullYear(), month: new Date().getMonth() + 1,
  period: "month", categories: [], items: [], total: 0, offset: 0,
  editing: null, txType: "expense", txCat: null,
  mode: "tx", rules: [], budgets: [], budgetEdit: null,
  accounts: [], allAccounts: [], rates: { CZK: 1 }, txAcc: null, goals: [], base: "CZK",
};
const $ = (id) => document.getElementById(id);
const fmt = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 0, maximumFractionDigits: 2 });
// Keep in step with app/rates.py CURRENCIES. Names come from the browser in the chosen language.
const CUR = { CZK: "Kč", EUR: "€", USD: "$", GBP: "£", CHF: "CHF", PLN: "zł", HUF: "Ft", TRY: "₺", CNY: "CN¥", JPY: "JP¥",
  KRW: "₩", KZT: "₸", UAH: "₴", UZS: "UZS", KGS: "KGS", GEL: "₾" };
const CURRENCY_CODES = Object.keys(CUR);
const curName = (() => {
  let dn = null; try { dn = new Intl.DisplayNames(LOCALE, { type: "currency" }); } catch {}
  return (code) => { const n = dn ? dn.of(code) : code; return n ? cap(n) : code; };
})();
const curLabel = (code) => `${CUR[code]} — ${curName(code)}`;
// Without a currency an amount is in the user's main currency (state.base).
const money = (v, cur) => { cur = cur || state.base; return fmt.format(Number(v)) + " " + (CUR[cur] || cur); };
// Forms and lists work in the main currency; an account keeps its own. ČNB rates are crowns for one unit.
function convertCur(amount, from, to) {
  if (from === to) return Number(amount);
  const r = (c) => (c === "CZK" ? 1 : Number(state.rates?.[c]));
  return r(from) && r(to) ? Number(amount) * r(from) / r(to) : null;
}
// What to show for an operation or payment: the amount in the main currency, plus the account's own when it differs.
function shownAmount(amount, base, cur) {
  cur = cur || "CZK";
  const main = base != null ? Number(base) : cur === state.base ? Number(amount) : convertCur(amount, cur, state.base);
  if (main == null) return { main: money(amount, cur), extra: "" };
  return { main: money(main), extra: cur !== state.base ? money(amount, cur) : "" };
}
const parseAmount = (v) => { const raw = String(v || "").replace(/[\s\u00a0]/g, "").replace(",", "."); return raw ? Number(raw) : NaN; };
const pct = (v) => new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1 }).format(v) + (LANG === "cs" ? "\u00a0%" : "%");
const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
const catColor = (id) => id == null ? "#9AA1B2" : PALETTE[(id - 1) % PALETTE.length];

const TOKEN_KEY = "md_token", EMAIL_KEY = "md_email";
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  del(k) { try { localStorage.removeItem(k); } catch {} },
};
async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  const token = store.get(TOKEN_KEY);
  if (token) headers.Authorization = "Bearer " + token;
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401 && !path.startsWith("/auth/")) { logout(T("Сессия закончилась — войдите снова")); throw new Error(T("Нужно войти")); }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    let msg = T("Не удалось выполнить действие");
    if (data && typeof data.detail === "string") msg = translate(data.detail);
    else if (data && Array.isArray(data.detail)) {
      const f = data.detail.map((d) => d.loc.at(-1));
      msg = f.includes("password") ? T("Пароль должен быть не короче 8 символов")
          : f.includes("email") ? T("Проверьте email — например, name@gmail.com")
          : T("Проверьте поля: ") + f.join(", ");
    }
    throw new Error(msg);
  }
  return data;
}
function translate(msg) {
  if (msg.includes("Demo is unavailable")) return T("Демо сейчас недоступно — попробуйте позже");
  if (msg.includes("Assistant is off")) return T("Помощник на этом сервере пока не подключён");
  if (msg.includes("Assistant daily limit")) return T("На сегодня вопросы закончились — лимит обновится завтра");
  if (msg.includes("Assistant is busy")) return T("Помощник сейчас перегружен — попробуйте через минуту");
  if (msg.includes("Assistant is unavailable")) return T("Помощник временно недоступен — попробуйте позже");
  if (msg.includes("Assistant could not answer")) return T("Не получилось ответить — попробуйте задать вопрос по-другому");
  if (msg.includes("Email already registered")) return T("Этот email уже зарегистрирован — попробуйте войти");
  if (msg.includes("needs columns date and amount")) return T("В первой строке файла нужны колонки «Дата» и «Сумма»");
  if (msg.includes("The file is empty")) return T("Файл пустой");
  if (msg.includes("too large")) return T("Файл слишком большой (максимум 2 МБ)");
  if (msg.includes("Too many rows")) return T("Слишком много строк (максимум 5000) — разделите файл");
  if (msg.includes("unknown text encoding")) return T("Не удалось прочитать файл — сохраните его как CSV в кодировке UTF-8");
  if (msg.includes("Reset link is invalid")) return T("Ссылка недействительна или устарела. Запросите новую.");
  if (msg.includes("Current password is wrong")) return T("Текущий пароль введён неверно");
  if (msg.includes("not configured")) return T("Восстановление пароля по почте на этом сервере пока не настроено");
  if (msg.includes("Wrong email or password")) return T("Неверный email или пароль");
  const wait = msg.match(/Too many attempts, try again in (\d+) seconds/);
  if (wait) { const sec = Number(wait[1]); return `${T("Слишком много попыток. Попробуйте через {0}", sec < 90 ? sec + T(" сек.") : Math.ceil(sec / 60) + T(" мин."))}`; }
  if (msg.includes("Account with this name")) return T("Счёт с таким названием уже есть");
  if (msg.includes("Currency can't be changed")) return T("Валюту нельзя поменять: на счёте уже есть операции");
  if (msg.includes("at least one active account")) return T("Нужен хотя бы один активный счёт");
  if (msg.includes("at least one account")) return T("Это последний счёт — его нельзя удалить");
  if (msg.includes("archive it instead")) return T("На счёте есть операции — его можно только убрать в архив");
  if (msg.includes("two different accounts")) return T("Выберите два разных счёта");
  if (msg.includes("Exchange rate")) return T("Курс ЧНБ сейчас недоступен — попробуйте чуть позже");
  if (msg.includes("more than was saved")) return T("Нельзя забрать больше, чем отложено");
  if (msg.includes("Too many keys")) return T("Слишком много ключей — удалите старый");
  if (msg.includes("Account does not exist")) return T("Такого счёта нет");
  if (msg.includes("already exists")) return T("Такая категория уже есть");
  if (msg.includes("not found")) return T("Запись не найдена — возможно, её уже удалили");
  if (msg.includes("is for")) return T("Эта категория относится к другому типу операции");
  return msg;
}
let toastTimer;
function toast(text, error = false) {
  const t = $("toast");
  t.textContent = text; t.className = "toast show" + (error ? " error" : "");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.className = "toast"), 2600);
}
function confirmBox(title, text) {
  return new Promise((resolve) => {
    $("confirmTitle").textContent = title; $("confirmText").textContent = text;
    const d = $("confirmDialog"); d.showModal();
    const done = (v) => { d.close(); $("confirmYes").onclick = $("confirmNo").onclick = null; resolve(v); };
    $("confirmYes").onclick = () => done(true); $("confirmNo").onclick = () => done(false);
    d.oncancel = () => resolve(false);
  });
}
