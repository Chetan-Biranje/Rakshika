const CACHE = "universal-os-shell-v25";
const SHELL = ["/", "/index.html", "/styles.css", "/app.js", "/offline-vault.js", "/manifest.webmanifest", "/art/code.webp", "/art/research.webp", "/art/business.webp", "/art/personal.webp", "/art/owl.webp"];
self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL.map(path => new Request(new URL(path, self.location.origin), {credentials: "omit", cache: "reload", redirect: "error"})))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith("universal-os-shell-") && key !== CACHE).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  // Only public, explicitly listed shell assets may be served from Cache Storage.
  // API, authenticated, query-bearing and other requests remain network-only.
  if (url.origin !== self.location.origin || request.method !== "GET" ||
      url.search || !SHELL.includes(url.pathname) || request.headers.has("Authorization")) return;
  event.respondWith(fetch(request).catch(async () => {
    const cache = await caches.open(CACHE);
    return (await cache.match(url.pathname)) || Response.error();
  }));
});
