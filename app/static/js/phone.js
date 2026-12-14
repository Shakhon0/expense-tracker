// The /phone page: shows the app inside an iPhone frame next to the desktop version, for design checks.
const MODELS = {
  pro: { w: 393, h: 852, name: "iPhone 15 Pro · 393×852" },
  max: { w: 430, h: 932, name: "iPhone 15 Pro Max · 430×932" },
  se:  { w: 375, h: 667, name: "iPhone SE · 375×667" },
};
const DESK_W = 1280;
const phone = document.getElementById("phoneFrame"), desk = document.getElementById("desk");
document.getElementById("deskUrl").textContent = location.host + "/";

function setModel(key) {
  const m = MODELS[key];
  // leave room for the frame on small laptop screens
  const maxH = window.innerHeight - 150, scale = Math.min(1, maxH / (m.h + 26));
  const statusH = key === "se" ? 20 : 54; // the system status bar sits above the app, like in a home-screen app
  phone.style.width = m.w + "px"; phone.style.height = (m.h - statusH) + "px";
  const dev = document.getElementById("device");
  dev.className = "device" + (key === "se" ? " se" : "");
  dev.style.transform = `scale(${scale})`; dev.style.transformOrigin = "top center";
  dev.style.marginBottom = `${(m.h + 26) * (scale - 1)}px`;
  document.getElementById("phoneLabel").textContent = m.name;
  document.querySelectorAll("[data-model]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.model === key));
}
function fitDesktop() {
  const vp = document.getElementById("deskViewport"), w = vp.clientWidth || 800;
  const scale = w / DESK_W, h = Math.max(520, window.innerHeight - 170);
  desk.style.width = DESK_W + "px"; desk.style.height = h / scale + "px";
  desk.style.transform = `scale(${scale})`; vp.style.height = h + "px";
}
document.querySelectorAll("[data-model]").forEach((b) => b.onclick = () => setModel(b.dataset.model));
document.getElementById("reload").onclick = () => { phone.contentWindow.location.reload(); desk.contentWindow.location.reload(); };
document.getElementById("onlyPhone").onclick = (e) => {
  const on = document.body.classList.toggle("only-phone"); e.currentTarget.setAttribute("aria-pressed", on);
};
addEventListener("resize", () => { fitDesktop(); setModel(document.querySelector('[data-model][aria-pressed="true"]').dataset.model); });
setModel("pro"); fitDesktop();
const tick = () => { const d = new Date(); document.getElementById("clock").textContent = d.getHours() + ":" + String(d.getMinutes()).padStart(2, "0"); };
tick(); setInterval(tick, 30000);
// Status bar follows the site's light/dark theme (the site saves it in localStorage)
function syncTheme() {
  let t = null; try { t = localStorage.getItem("md_theme"); } catch (e) {}
  if (!t) t = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  document.querySelector(".status").classList.toggle("dark", t === "dark");
}
syncTheme(); addEventListener("storage", syncTheme);
