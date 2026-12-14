/*
 * Service worker de Setlines (lot L11) : l'application s'installe et s'ouvre vite, même avec un
 * réseau faible. Règle de confidentialité : AUCUNE réponse de l'API n'est mise en cache. Les données
 * dépendent des droits de la personne connectée ; elles ne doivent jamais rester sur l'appareil ni
 * passer d'un compte à l'autre. Seuls la coquille de l'application et ses fichiers statiques le sont.
 */
const VERSION = 'setline-v2'
const SHELL = ['/', '/offline.html', '/manifest.webmanifest', '/favicon.svg', '/icons/icon-192.png']

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  // Données : toujours le réseau, jamais le cache
  if (url.origin === self.location.origin && url.pathname.startsWith('/api/')) return

  // Pages : le réseau d'abord ; hors connexion, la dernière coquille ou la page d'attente
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone()
          caches.open(VERSION).then((cache) => cache.put('/', copy))
          return response
        })
        .catch(() => caches.match('/').then((r) => r || caches.match('/offline.html'))),
    )
    return
  }

  // Fichiers statiques (noms versionnés, polices comprises) et icônes : le cache d'abord
  const cacheable = url.origin === self.location.origin && /^\/(assets|icons)\//.test(url.pathname)
  if (!cacheable) return
  event.respondWith(
    caches.match(request).then(
      (hit) =>
        hit ||
        fetch(request).then((response) => {
          if (response.ok) {
            const copy = response.clone()
            caches.open(VERSION).then((cache) => cache.put(request, copy))
          }
          return response
        }),
    ),
  )
})
