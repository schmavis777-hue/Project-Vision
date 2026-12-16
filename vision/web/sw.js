// Vision Service Worker – macht das HUD auf dem Handy installierbar.
// Die Oberfläche wird zwischengespeichert, Antworten (API) kommen immer live vom PC.
const CACHE = "vision-v1";
const SHELL = ["/", "/icon.svg", "/icon-192.png", "/manifest.webmanifest",
  "/fonts/orbitron-latin-700-normal.woff2", "/fonts/rajdhani-latin-500-normal.woff2",
  "/fonts/share-tech-mono-latin-400-normal.woff2"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).catch(() => {})); self.skipWaiting(); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))); self.clients.claim(); });
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api/")) return;   // API nie cachen
  e.respondWith(fetch(e.request).then(r => { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); return r; })
    .catch(() => caches.match(e.request, {ignoreSearch: true})));
});
