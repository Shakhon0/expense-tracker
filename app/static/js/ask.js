// The assistant: «Спроси про свои деньги». The server asks Claude, which reads this person's own
// operations, accounts, budgets and goals through read-only tools. The conversation lives only here,
// on the page; each question is sent with the recent messages and nothing is stored on the server.

const ASK_OK_KEY = "md_ask_ok";
const ASK_SUGGESTIONS = [
  "Сколько я потратил в этом месяце?",
  "На что уходит больше всего денег?",
  "Сравни мои траты с прошлым месяцем",
  "Уложусь ли я в бюджеты?",
];
const ask = { enabled: false, left: 0, limit: 0, history: [], busy: false, error: "", pending: "" };

let assistantReady = Promise.resolve();
function loadAssistant() { return (assistantReady = checkAssistant(2)); }
async function checkAssistant(tries) {
  try {
    const r = await api("/assistant");
    Object.assign(ask, { enabled: r.enabled, left: r.left_today, limit: r.daily_limit });
  } catch {
    // a weak signal must not hide the assistant until the next start: try once more
    if (tries > 1) { await new Promise((ok) => setTimeout(ok, 3000)); return checkAssistant(tries - 1); }
  }
  document.querySelectorAll("[data-ask-only]").forEach((el) => (el.hidden = !ask.enabled));
}

function openAsk(question = "") {
  showTab("ask");
  const agreed = store.get(ASK_OK_KEY) === "1";
  $("askOff").hidden = ask.enabled;
  $("askIntro").hidden = !ask.enabled || agreed;
  $("askChat").hidden = !ask.enabled || !agreed;
  renderAsk();
  if (!ask.enabled) return;
  if (!agreed) { ask.pending = question; return; }
  if (question) sendAsk(question);
  else setTimeout(() => $("askText").focus(), 50);
}

$("askAgree").onclick = () => {
  store.set(ASK_OK_KEY, "1");
  const q = ask.pending; ask.pending = "";
  openAsk(q);
};

// The answer is plain text with "- " list items and **bold**; built as DOM nodes, never as HTML.
function answerNode(text) {
  const box = document.createElement("div");
  let list = null;
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) { list = null; continue; }
    const item = line.match(/^[-•*]\s+(.*)$/);
    let target;
    if (item) {
      if (!list) { list = document.createElement("ul"); box.append(list); }
      target = document.createElement("li"); list.append(target);
    } else {
      list = null; target = document.createElement("p"); box.append(target);
    }
    (item ? item[1] : line).split(/(\*\*[^*]+\*\*)/).forEach((part) => {
      if (/^\*\*[^*]+\*\*$/.test(part)) { const b = document.createElement("strong"); b.textContent = part.slice(2, -2); target.append(b); }
      else if (part) target.append(part);
    });
  }
  return box;
}

function renderAsk() {
  const log = $("askLog");
  log.replaceChildren(...ask.history.map((m) => {
    const el = document.createElement("div");
    el.className = "ask-msg " + (m.role === "user" ? "me" : "bot");
    if (m.role === "user") el.textContent = m.content; else el.append(answerNode(m.content));
    return el;
  }));
  if (ask.busy) {
    const t = document.createElement("div");
    t.className = "ask-msg bot ask-typing";
    t.setAttribute("aria-label", T("Помощник думает…"));
    t.innerHTML = "<i></i><i></i><i></i>";
    log.append(t);
  }
  if (ask.error) {
    const e = document.createElement("p");
    e.className = "ask-error"; e.textContent = ask.error;
    log.append(e);
  }
  $("askSugg").hidden = ask.history.length > 0 || ask.busy;
  $("askSugg").innerHTML = ASK_SUGGESTIONS.map((s) => `<button type="button" class="chip">${esc(T(s))}</button>`).join("");
  $("askNew").hidden = !ask.history.length || ask.busy;
  $("askSend").disabled = ask.busy;
  $("askLeft").textContent = ask.left > 0 ? T("Осталось вопросов на сегодня: {0}", ask.left) : T("На сегодня вопросы закончились — лимит обновится завтра");
  const last = log.lastElementChild;
  if (last && !$("askChat").hidden) last.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

async function sendAsk(text) {
  text = text.trim();
  if (!text || ask.busy) return;
  ask.error = "";
  ask.history.push({ role: "user", content: text });
  ask.busy = true;
  $("askText").value = ""; growAsk();
  renderAsk();
  try {
    const r = await api("/assistant/ask", { method: "POST", body: JSON.stringify({ messages: ask.history.slice(-10) }) });
    ask.history.push({ role: "assistant", content: r.answer });
    ask.left = r.left_today;
  } catch (err) {
    ask.history.pop(); // not answered: give the question back so it can be sent again
    $("askText").value = text; growAsk();
    ask.error = err.message;
  } finally {
    ask.busy = false;
    renderAsk();
  }
}

function growAsk() {
  const t = $("askText");
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, 140) + "px";
}

$("askForm").onsubmit = (e) => { e.preventDefault(); sendAsk($("askText").value); };
$("askText").addEventListener("input", growAsk);
$("askText").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendAsk($("askText").value); }
});
$("askSugg").onclick = (e) => { const b = e.target.closest("button"); if (b) sendAsk(b.textContent); };
$("askNew").onclick = () => { ask.history = []; ask.error = ""; renderAsk(); $("askText").focus(); };
$("askOpen").onclick = () => openAsk();
