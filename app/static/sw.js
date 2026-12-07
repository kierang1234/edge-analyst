// Minimal service worker so the app is installable; always goes to the network
// (market data must be live), with the app shell as an offline fallback.
const SHELL = "edge-shell-v5";
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(["/", "/static/styles.css", "/static/terminal.css", "/static/app.js", "/static/icon-192.png"])));
  self.skipWaiting();
});
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== SHELL).map((k) => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  // Files whose URL carries their version (?v=<hash>, vendor/<name>-<version>) never change: let the browser cache serve them.
  // Everything else (the page itself) is re-checked every time, so a deploy shows up on the next load.
  const versioned = url.searchParams.has("v") || url.pathname.startsWith("/static/vendor/");
  e.respondWith(fetch(e.request, versioned ? {} : { cache: "no-cache" }).catch(() => caches.match(e.request, { ignoreSearch: true })));
});

// Push notifications (4 Dec 2026): the same alerts as the emails. The tag makes a repeated alert replace the old one.
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = { title: "Edge Analyst", body: e.data ? e.data.text() : "" }; }
  const title = d.title || "Edge Analyst";
  e.waitUntil(self.registration.showNotification(title, {
    body: d.body || "", icon: d.icon || "/static/icon-192.png", badge: d.badge || "/static/icon-192.png",
    tag: d.tag || title, renotify: true, data: { url: d.url || "/?m=trade" },
  }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || "/?m=trade", self.location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
    const w = wins.find((c) => new URL(c.url).origin === self.location.origin);
    if (w) return w.focus().then((c) => (c && "navigate" in c ? c.navigate(url) : c)).catch(() => w.focus());
    return self.clients.openWindow(url);
  }));
});
