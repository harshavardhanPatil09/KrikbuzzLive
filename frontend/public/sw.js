/* Krikbuzz Live service worker — caches ONLY public shell assets and the last public match snapshot.
 * Never caches auth, predictions, chat, admin, or WebSocket traffic.
 */
const SHELL_CACHE = "krikbuzz-shell-v1";
const PUBLIC_DATA_CACHE = "krikbuzz-public-score-v1";
const SHELL_ASSETS = ["/manifest.json", "/icon.png", "/icon-mark.png", "/wicket.js"];
const PUBLIC_API_ALLOWLIST = new Set([
  "/api/matches/demo",
  "/api/matches/demo/scorecard",
]);

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  const keep = new Set([SHELL_CACHE, PUBLIC_DATA_CACHE]);
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => !keep.has(k)).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Never intercept WebSockets or private/mutating endpoints.
  if (url.pathname.startsWith("/ws")) return;
  if (url.pathname.startsWith("/api/")) {
    if (!PUBLIC_API_ALLOWLIST.has(url.pathname)) return;
    event.respondWith(
      fetch(req)
        .then(async (res) => {
          if (res.ok) {
            const copy = res.clone();
            const headers = new Headers(copy.headers);
            headers.set("x-krikbuzz-cached-at", new Date().toISOString());
            const body = await copy.arrayBuffer();
            const stamped = new Response(body, {
              status: copy.status,
              statusText: copy.statusText,
              headers,
            });
            const cache = await caches.open(PUBLIC_DATA_CACHE);
            await cache.put(url.pathname, stamped);
          }
          return res;
        })
        .catch(async () => {
          const cache = await caches.open(PUBLIC_DATA_CACHE);
          const cached = await cache.match(url.pathname);
          if (cached) return cached;
          return new Response(JSON.stringify({ detail: "Offline" }), {
            status: 503,
            headers: { "Content-Type": "application/json" },
          });
        })
    );
    return;
  }

  if (SHELL_ASSETS.includes(url.pathname)) {
    event.respondWith(
      caches.match(req).then((hit) => hit || fetch(req))
    );
  }
});
