const CACHE = 'mindvault-shell-v9'
const SHELL = ['/', '/index.html', '/manifest.webmanifest', '/icons/mindvault.svg', '/icons/mindvault-32.png', '/icons/mindvault-180.png', '/icons/mindvault-192.png', '/icons/mindvault-512.png', '/icons/mindvault-maskable-512.png']

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)))
  self.skipWaiting()
})

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key)))))
  self.clients.claim()
})

self.addEventListener('fetch', event => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return
  event.respondWith(fetch(request).then(response => {
    if (response.ok && (request.mode === 'navigate' || SHELL.includes(url.pathname))) {
      const copy = response.clone()
      caches.open(CACHE).then(cache => cache.put(request, copy))
    }
    return response
  }).catch(async () => (await caches.match(request)) || (request.mode === 'navigate' ? caches.match('/index.html') : undefined)))
})
