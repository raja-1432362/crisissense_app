// App shell cache (network-first for HTML/navigation so updates appear immediately; offline fallback).
const SHELL = 'cs-shell-v2';
const FILES = ['/manifest.webmanifest', '/icon.svg'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((ks) => Promise.all(ks.filter((k) => k !== SHELL && k !== 'cs-guidance').map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});
self.addEventListener('fetch', (e) => {
  const r = e.request;
  const u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin) return;
  if (u.pathname === '/api/v1/guidance') {
    e.respondWith(
      fetch(r)
        .then((res) => {
          const c = res.clone();
          caches.open('cs-guidance').then((x) => x.put(r, c));
          return res;
        })
        .catch(() => caches.match(r)),
    );
    return;
  }
  if (u.pathname.startsWith('/api/')) return;
  if (r.mode === 'navigate' || u.pathname === '/' || u.pathname.endsWith('.html')) {
    e.respondWith(
      fetch(r)
        .then((res) => {
          const c = res.clone();
          caches.open(SHELL).then((x) => x.put(r, c));
          return res;
        })
        .catch(() => caches.match(r, { ignoreSearch: true })),
    );
    return;
  }
  e.respondWith(caches.match(r, { ignoreSearch: true }).then((hit) => hit || fetch(r)));
});
