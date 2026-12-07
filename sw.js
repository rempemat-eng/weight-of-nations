/* Offline support for The Weight of Nations.
   Own files are fetched from the network first, so refreshed data and code arrive as soon as they are published;
   the cached copy is used when the network is slow or absent. Libraries and fonts never change, so they are served from the cache. */
const CACHE = "weight-of-nations-v11";
const OWN = ["./", "index.html", "styles.css", "app.js", "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png", "icons/favicon.svg",
  "data/countries.json", "data/world.json", "data/flags.json", "data/regions/index.json", "data/trade.json", "data/timezones.json", "data/estimates.json", "data/indicators.json"];
const LIBS = ["https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js", "https://cdnjs.cloudflare.com/ajax/libs/topojson/3.0.2/topojson.min.js"];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache =>
    cache.addAll(OWN).then(() => Promise.all(LIBS.map(url => cache.add(url).catch(() => null))))
  ).then(() => self.skipWaiting()));
});

self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

function networkFirst(request) {
  const cached = caches.match(request, {ignoreSearch: true});
  const fresh = fetch(request).then(response => {
    if (response.ok) { const copy = response.clone(); caches.open(CACHE).then(cache => cache.put(request, copy)); }
    return response;
  });
  const slow = new Promise(resolve => setTimeout(resolve, 4000)).then(() => cached);
  return Promise.race([fresh, slow.then(hit => hit || fresh)]).catch(() => cached.then(hit => hit || caches.match("index.html")));
}

function cacheFirst(request) {
  return caches.match(request).then(hit => hit || fetch(request).then(response => {
    const copy = response.clone(); caches.open(CACHE).then(cache => cache.put(request, copy));
    return response;
  }));
}

self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET") return;
  event.respondWith(new URL(request.url).origin === self.location.origin ? networkFirst(request) : cacheFirst(request));
});
