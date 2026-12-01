// Keeps the page working without a connection: the files are cached the first time, and the Discord posts still wait in the page.
const CACHE = "chest-counter-v1";
const FILES = ["./", "index.html", "counter.js", "manifest.webmanifest", "icon-192.png", "icon-512.png"];
self.addEventListener("install", event => event.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES))));
self.addEventListener("activate", event => event.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))));
self.addEventListener("fetch", event => {
  if (event.request.method !== "GET" || new URL(event.request.url).origin !== location.origin) return;
  event.respondWith(fetch(event.request).then(r => {
    const copy = r.clone(); caches.open(CACHE).then(c => c.put(event.request, copy)); return r;
  }).catch(() => caches.match(event.request)));
});
