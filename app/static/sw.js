// Service worker: makes the site installable and opens instantly.
// The page shell is cached; data (API calls) always comes from the server,
// so you never see stale numbers.
const CACHE = "moi-dengi-v4"; // v4: interface languages (/static/i18n/)
const SHELL = ["/", "/manifest.webmanifest", "/static/icons/icon-192.png", "/static/icons/apple-touch-icon.png", "/static/fonts/onest.css",
  "/static/fonts/onest-cyrillic-wght-normal.woff2", "/static/fonts/onest-latin-wght-normal.woff2"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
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
    fetch(e.request)
      .then((res) => { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return res; })
      .catch(() => caches.match(e.request))
  );
});
