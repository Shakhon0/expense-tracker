// The quick button: an iPhone shortcut that records a spoken phrase (POST /hooks/say) without opening
// the app, and Android's icon shortcuts (manifest.webmanifest), which open the app at /?go=…
// Loaded by index.html in order; all files share one global scope (no build step).

function openFast() {
  $("sayUrl").textContent = location.origin + "/hooks/say";
  $("fastKeyArea").innerHTML = "";
  const ready = Boolean(authCfg.say_shortcut_url);
  $("fastReady").hidden = !ready; $("fastManual").hidden = ready;
  if (ready) $("fastLink").href = authCfg.say_shortcut_url;
  // this phone's own steps come first
  const android = /Android/i.test(navigator.userAgent);
  $("fastIphone").parentNode.insertBefore(...(android ? [$("fastAndroid"), $("fastIphone")] : [$("fastIphone"), $("fastAndroid")]));
  $("fastDialog").showModal();
}
$("fastClose").onclick = () => $("fastDialog").close();
$("fastKey").onclick = () => makeAndCopyKey($("fastKeyArea"), T("Быстрая кнопка"));

// /?go=say | expense | ask — read once, before the login screen can appear, and used after start-up
const goTo = new URLSearchParams(location.search).get("go");
async function runGo() {
  if (!goTo) return;
  history.replaceState(null, "", location.pathname);
  if (goTo === "expense") { openTx(); setTxType("expense"); }
  else if (goTo === "ask") { await assistantReady; openAsk(); }
  else if (goTo === "say") { if (canListen) startListening(); else $("sayText").focus(); }
}
