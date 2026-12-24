// Apple Pay / Android: personal keys and the one-step shortcut setup that records payments automatically.
// Loaded by index.html in order; all files share one global scope (no build step).
/* ---------- Apple Pay / Android ---------- */
async function loadKeys() {
  const keys = await api("/api-keys");
  $("keyList").innerHTML = keys.length ? `<p class="data-hint" style="margin-top:12px">${T("Ваши ключи:")}</p>` + keys.map((k) => `
    <div class="key-box"><code>${esc(k.name)} · ${esc(k.prefix)}…</code>
      <span class="data-hint" style="margin:0">${k.last_used_at ? T("использован {0}", niceDate(k.last_used_at.slice(0, 10))) : T("ещё не использован")}</span>
      <button class="icon-btn" data-key-del="${k.id}" aria-label="${T("Удалить ключ {0}", esc(k.name))}">✕</button></div>`).join("") : "";
}
$("autoBtn").onclick = () => {
  $("accountMenu").hidden = true;
  $("hookUrl").textContent = location.origin + "/hooks/payment";
  $("keyArea").innerHTML = ""; $("quickKeyArea").innerHTML = "";
  const quick = Boolean(authCfg.shortcut_url);
  $("quickSetup").hidden = !quick;
  $("manualSetup").open = !quick;
  if (quick) $("quickLink").href = authCfg.shortcut_url;
  loadKeys().catch((e) => toast(e.message, true));
  $("autoDialog").showModal();
};
$("autoClose").onclick = () => $("autoDialog").close();
$("keyCreate").onclick = async () => {
  let k;
  try { k = await api("/api-keys", { method: "POST", body: JSON.stringify({ name: "iPhone" }) }); } catch (e) { toast(e.message, true); return; }
  $("keyArea").innerHTML = `<p class="data-hint">${T("Скопируйте ключ сейчас — больше он показан не будет:")}</p>
    <div class="key-box"><code id="newKey">${esc(k.key)}</code><button type="button" class="btn btn-ghost" id="copyKey">${T("Копировать")}</button></div>`;
  $("copyKey").onclick = async () => {
    try { await navigator.clipboard.writeText(k.key); toast(T("Ключ скопирован")); }
    catch { const r = document.createRange(); r.selectNodeContents($("newKey")); getSelection().removeAllRanges(); getSelection().addRange(r); toast(T("Выделено — нажмите «Копировать» в меню")); }
  };
  loadKeys();
};
// Create a key, copy it and show it in `area` (used here and by the quick button, fast.js)
async function makeAndCopyKey(area, name) {
  // Safari allows writing to the clipboard only inside the tap itself, so the key
  // is handed over as a promise that the server request fills in.
  const keyPromise = api("/api-keys", { method: "POST", body: JSON.stringify({ name }) });
  let copied = false;
  try {
    if (window.ClipboardItem && navigator.clipboard?.write) {
      await navigator.clipboard.write([new ClipboardItem({ "text/plain": keyPromise.then((k) => new Blob([k.key], { type: "text/plain" })) })]);
      copied = true;
    }
  } catch {}
  let k;
  try { k = await keyPromise; } catch (e) { toast(e.message, true); return; }
  if (!copied) { try { await navigator.clipboard.writeText(k.key); copied = true; } catch {} }
  area.innerHTML = `<p class="data-hint">${T("{0}Сохраните его — больше он показан не будет:", copied ? T("Ключ скопирован. ") : "")}</p>
    <div class="key-box"><code>${esc(k.key)}</code></div>`;
  toast(copied ? T("Ключ скопирован — теперь добавьте команду") : T("Ключ создан — скопируйте его"));
  loadKeys();
}
$("quickKey").onclick = () => makeAndCopyKey($("quickKeyArea"), "iPhone");
$("keyList").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-key-del]"); if (!b) return;
  if (!(await confirmBox(T("Удалить ключ?"), T("Автоматизация с этим ключом перестанет добавлять траты.")))) return;
  try { await api(`/api-keys/${b.dataset.keyDel}`, { method: "DELETE" }); } catch (err) { toast(err.message, true); return; }
  loadKeys();
});
