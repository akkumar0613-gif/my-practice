/* Reel Maker minimal service worker — network passthrough (koi cache nahi,
   taaki backend edits turant dikhein). Isse link "Add to Home screen" par
   app ki tarah install hota hai. */
self.addEventListener("install", () => {
  self.skipWaiting();
});
self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});
self.addEventListener("fetch", () => {
  /* network only — no caching */
});
