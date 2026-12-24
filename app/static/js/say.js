// Quick entry by voice or one line of text: «сегодня купил кофе в Старбаксе 150 крон».
// The server reads the phrase into a draft (no AI); the usual form opens filled in, and the person
// checks it and taps Save, so a misheard word never lands in the balance on its own.
// On iPhone the keyboard's microphone (dictation) types into the line; where the browser can listen
// itself (Chrome, Android, desktop Safari) a microphone button appears too.

const Listen = window.SpeechRecognition || window.webkitSpeechRecognition;
// iOS does not let home-screen apps listen through the browser; there the keyboard's dictation is used
const canListen = Boolean(Listen) && !navigator.standalone;

async function sayPhrase(text) {
  text = text.trim();
  if (!text) { $("sayText").focus(); return; }
  // a question («сколько я потратил на кафе?») goes to the assistant instead of becoming an operation
  if (ask.enabled && /[?？؟]\s*$/.test(text)) { $("sayText").value = ""; openAsk(text); return; }
  let draft;
  try {
    draft = await api("/transactions/parse", { method: "POST", body: JSON.stringify({ text }) });
  } catch (err) { toast(err.message, true); return; }
  if (!draft.understood) {
    toast(T("Не нашёл сумму. Скажите, например: «кофе 79» или «зарплата 30 000»"), true);
    $("sayText").focus();
    return;
  }
  // a currency none of the accounts use: fetch today's rates so the form can show the conversion
  if (draft.currency !== "CZK" && !Number(state.rates?.[draft.currency])) {
    try { const r = await api("/rates"); state.rates = { ...r.rates, ...state.rates }; } catch {}
  }
  openTx();
  setTxType(draft.type);
  state.txTyped = draft.currency;
  state.txCat = draft.category_id;
  renderTxCats();
  renderTxAccounts();
  $("txTitle").textContent = T("Проверьте и сохраните");
  $("txAmount").value = String(Number(draft.amount)).replace(".", ",");
  $("txDate").value = draft.date;
  $("txNote").value = draft.description || "";
  updateTxConversion();
  $("sayText").value = "";
}

$("sayForm").onsubmit = (e) => { e.preventDefault(); sayPhrase($("sayText").value); };

function startListening() {
  const rec = new Listen();
  rec.lang = window.LOCALE || "ru-RU";
  rec.interimResults = false;
  rec.maxAlternatives = 1;
  $("sayMic").classList.add("listening");
  $("sayText").placeholder = T("Слушаю…");
  rec.onresult = (e) => {
    const heard = e.results[0][0].transcript;
    $("sayText").value = heard;
    sayPhrase(heard);
  };
  rec.onerror = (e) => {
    $("sayText").focus(); // couldn't listen: typing still works
    if (e.error === "not-allowed") toast(T("Разрешите доступ к микрофону в настройках браузера"), true);
  };
  rec.onend = () => {
    $("sayMic").classList.remove("listening");
    $("sayText").placeholder = T("Например: кофе 79");
  };
  try { rec.start(); } catch { rec.onend(); }
}
if (canListen) { $("sayMic").hidden = false; $("sayMic").onclick = startListening; }
