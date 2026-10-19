// Service worker: shows the "Can't reach the Asus" page when the app can't be
// reached, never an empty feed. It caches that page only: no feed data, no API
// answers, so nothing the phone shows is ever stale.
"use strict";

// Bump whenever offline.html changes: the new worker caches it again and
// "activate" deletes the old copy.
const CACHE = "offline-v1";
const OFFLINE = "/offline";
// What `tailscale serve` answers when the app behind it is down.
const UNREACHABLE = [502, 503, 504];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.add(OFFLINE))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  // Only page loads: the CSS, scripts and swipe POSTs go to the network untouched.
  if (event.request.mode !== "navigate") return;
  event.respondWith(
    fetch(event.request)
      .then((response) =>
        UNREACHABLE.includes(response.status) ? offline(response) : response,
      )
      .catch(() => offline(Response.error())),
  );
});

// The cached page, or what we would have shown anyway if the cache is gone.
function offline(otherwise) {
  return caches.match(OFFLINE, { cacheName: CACHE }).then((page) => page || otherwise);
}
