// Service worker: makes the site installable and opens instantly.
// The page shell is cached; data (API calls) always comes from the server,
// so you never see stale numbers.
const CACHE = "moi-dengi-v14"; // v14: the quick button (fast.js), a visible assistant button
const SHELL = ["/", "/manifest.webmanifest", "/static/icons/icon-192.png", "/static/icons/apple-touch-icon.png", "/static/fonts/plex.css",
  "/static/fonts/ibm-plex-sans-cyrillic-wght-normal.woff2", "/static/fonts/ibm-plex-sans-latin-wght-normal.woff2",
  "/static/css/app.css", "/static/js/boot.js",
  ...["core", "home", "budgets", "recurring", "transactions", "accounts", "goals", "automation", "forms",
      "say", "ask", "fast", "onboarding", "controls", "calendar", "auth", "data", "app"].map((n) => `/static/js/${n}.js`)];

self.addEventListener("install", (e) => {
  // cache: "reload" skips the browser's HTTP cache, so a new version never stores old files
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: "reload" })))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  const isShell = url.pathname === "/" || url.pathname.startsWith("/static/") || url.pathname === "/manifest.webmanifest";
  if (!isShell) return; // API: straight to the network
  // Network first, cache as a fallback (e.g. weak signal in a shop)
  e.respondWith(
    fetch(e.request, { cache: "no-cache" })
      .then((res) => { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return res; })
      .catch(() => caches.match(e.request, { ignoreSearch: url.pathname === "/" })) // "/?go=say" is the same page
  );
});

// Budget notifications (Web Push). The server sends {title, body, url, tag}.
self.addEventListener("push", (e) => {
  let data = {};
  try { data = e.data ? e.data.json() : {}; } catch { data = { body: e.data ? e.data.text() : "" }; }
  e.waitUntil(self.registration.showNotification(data.title || "Мои деньги", {
    body: data.body || "",
    icon: "/static/icons/icon-192.png",
    badge: "/static/icons/icon-192.png",
    tag: data.tag, // a newer notice about the same budget replaces the older one
    data: { url: data.url || "/" },
  }));
});

// Tapping the notification opens the app (or brings it forward) on the budgets screen.
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const target = new URL(e.notification.data?.url || "/", location.origin).href;
  e.waitUntil((async () => {
    const wins = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const w of wins) {
      if (new URL(w.url).origin === location.origin) {
        await w.focus();
        w.postMessage({ type: "open", url: target });
        return;
      }
    }
    await self.clients.openWindow(target);
  })());
});
