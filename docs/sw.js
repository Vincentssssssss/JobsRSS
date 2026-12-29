// Replaces the CNY FX worker that used to be registered at this path: removes
// its caches, then unregisters itself. Other github.io project sites share this
// origin, so only the old FX cache names are touched.
const LEGACY_CACHE_NAMES = ["cny-fx-v1", "cny-fx-v2", "cny-fx-v3"];

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    Promise.all(LEGACY_CACHE_NAMES.map((key) => caches.delete(key)))
      .then(() => self.registration.unregister())
      .then(() => self.clients.matchAll({ type: "window" }))
      .then((clients) => {
        clients.forEach((client) => {
          if ("navigate" in client) {
            client.navigate(client.url).catch(() => {});
          }
        });
      })
  );
});
