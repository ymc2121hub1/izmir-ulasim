// İzmir Ulaşım - çevrimdışı önbellek (service worker)
// Uygulama dosyaları telefonda saklanır; canlı ESHOT verisi her zaman internetten gelir.
// Dosyalar güncellenince SURUM'ü artırın: telefonlar yeni sürümü indirir.
const SURUM = "izmir-ulasim-20261213-2";
const UYGULAMA = [
  "./", "./index.html", "./veri.js", "./dolmus.js", "./manifest.webmanifest",
  "./lib/leaflet.js", "./lib/leaflet.css",
  "./ikon/ikon-192.png", "./ikon/ikon-512.png", "./ikon/apple-touch-icon.png", "./ikon/favicon.png"
];
const HARITA = "izmir-ulasim-harita";
const HARITA_SINIR = 400;   // en fazla bu kadar harita karesi saklanır

self.addEventListener("install", e => {
  e.waitUntil(caches.open(SURUM).then(c => c.addAll(UYGULAMA)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== SURUM && k !== HARITA).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET") return;

  // Canlı otobüs verisi: asla önbellekten verme
  if (url.hostname === "openapi.izmir.bel.tr") return;

  // Harita kareleri: önce önbellek, yoksa internet (sınırlı sayıda saklanır)
  if (url.hostname.endsWith("arcgisonline.com") || url.hostname.endsWith("openstreetmap.org")) {
    e.respondWith(caches.open(HARITA).then(async c => {
      const var_ = await c.match(e.request); if (var_) return var_;
      const r = await fetch(e.request);
      if (r.ok || r.type === "opaque") {
        await c.put(e.request, r.clone());
        c.keys().then(ks => { if (ks.length > HARITA_SINIR) ks.slice(0, ks.length - HARITA_SINIR).forEach(k => c.delete(k)); });
      }
      return r;
    }).catch(() => fetch(e.request)));
    return;
  }

  // Uygulama dosyaları
  if (url.origin === location.origin) {
    // Ana sayfa: önce internet (güncel sürüm), internet yoksa önbellek
    if (e.request.mode === "navigate") {
      e.respondWith(fetch(e.request).then(r => { const kopya = r.clone(); caches.open(SURUM).then(c => c.put("./index.html", kopya)); return r; })
        .catch(() => caches.match("./index.html")));
      return;
    }
    // Diğerleri: önce önbellek
    e.respondWith(caches.match(e.request).then(r => r || fetch(e.request).then(rr => {
      if (rr.ok) { const kopya = rr.clone(); caches.open(SURUM).then(c => c.put(e.request, kopya)); }
      return rr;
    })));
  }
});
