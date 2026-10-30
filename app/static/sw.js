// Minimal service worker so the app is installable; always goes to the network
// (market data must be live), with the app shell as an offline fallback.
const SHELL = "edge-shell-v2";
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(["/", "/static/styles.css", "/static/app.js", "/static/icon-192.png"])));
  self.skipWaiting();
});
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== SHELL).map((k) => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  // cache: "no-cache" revalidates with the server every time, so a deploy shows up on the next load
  e.respondWith(fetch(e.request, { cache: "no-cache" }).catch(() => caches.match(e.request, { ignoreSearch: true })));
});
