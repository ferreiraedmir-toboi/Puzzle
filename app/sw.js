/* Service Worker do Puzzle Diário — Offline-first para iOS Safari 16.4+ */

const SHELL_CACHE = 'puzzle-diario-shell-v1';
const DATA_CACHE = 'puzzle-diario-data-v1';

const SHELL_ASSETS = [
  './',
  './index.html',
  './manifest.json',
  './css/styles.css',
  './js/main.js',
  './js/utils.js',
  './js/storage.js',
  './js/sync.js',
  './js/sudoku-ui.js',
  './js/crossword-ui.js',
  './js/push.js',
  './icons/icon.svg',
  './icons/apple-touch-icon.png',
  './icons/icon-192.png',
  './icons/icon-512.png',
];

function resolveScoped(relativePath) {
  const scope = (self.registration && self.registration.scope) || self.location.href;
  return new URL(relativePath, scope).toString();
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => {
      const urls = SHELL_ASSETS.map(resolveScoped);
      return cache.addAll(urls);
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== SHELL_CACHE && k !== DATA_CACHE)
          .map((k) => caches.delete(k))
      )
    ).then(() => self.clients.claim())
  );
});

function isDataRequest(url) {
  return url.pathname.includes('/data/') && url.pathname.endsWith('.json');
}

async function networkFirstData(request) {
  const cache = await caches.open(DATA_CACHE);
  try {
    const response = await fetch(request, { cache: 'no-cache' });
    if (response && response.ok) {
      await cache.put(request, response.clone());
    }
    return response;
  } catch (_err) {
    const cached = await cache.match(request);
    if (cached) return cached;
    return new Response(JSON.stringify({ offline: true, error: 'Recurso não disponível offline.' }), {
      status: 503,
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
    });
  }
}

async function cacheFirstShell(request) {
  const cache = await caches.open(SHELL_CACHE);
  const cached = await cache.match(request, { ignoreSearch: true });
  if (cached) {
    // Revalidação silenciosa em segundo plano quando online
    fetch(request)
      .then((res) => {
        if (res && res.ok) cache.put(request, res.clone());
      })
      .catch(() => {});
    return cached;
  }
  try {
    const response = await fetch(request);
    if (response && response.ok) {
      await cache.put(request, response.clone());
    }
    return response;
  } catch (_err) {
    if (request.mode === 'navigate') {
      const fallback = await cache.match(resolveScoped('./index.html'));
      if (fallback) return fallback;
    }
    return new Response('Offline', { status: 503 });
  }
}

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;

  if (isDataRequest(url)) {
    event.respondWith(networkFirstData(event.request));
    return;
  }
  event.respondWith(cacheFirstShell(event.request));
});

// Mensagem do app para pré-aquecer os próximos 7 dias no Cache Storage
self.addEventListener('message', (event) => {
  const msg = event.data;
  if (!msg || typeof msg !== 'object') return;
  if (msg.type === 'PREFETCH_DATA' && Array.isArray(msg.urls)) {
    event.waitUntil(
      caches.open(DATA_CACHE).then(async (cache) => {
        await Promise.all(
          msg.urls.map(async (u) => {
            try {
              const reqUrl = resolveScoped(u);
              const res = await fetch(reqUrl, { cache: 'no-cache' });
              if (res && res.ok) {
                await cache.put(reqUrl, res.clone());
              }
            } catch (_e) {
              // Ignora falhas individuais offline
            }
          })
        );
      })
    );
  }
});

// Web Push (iOS 16.4+ standalone e demais navegadores)
self.addEventListener('push', (event) => {
  let data = {
    title: 'Puzzle Diário',
    body: '🧩 Seus passatempos de hoje estão prontos',
    url: './',
    tag: 'puzzle-diario-daily',
  };
  try {
    if (event.data) {
      const parsed = event.data.json();
      data = { ...data, ...parsed };
    }
  } catch (_e) {
    if (event.data) {
      data.body = event.data.text();
    }
  }

  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: resolveScoped('./icons/icon-192.png'),
      badge: resolveScoped('./icons/icon-192.png'),
      tag: data.tag || 'puzzle-diario-daily',
      data: { url: resolveScoped(data.url || './') },
      renotify: true,
    })
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || resolveScoped('./');

  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clientsList) => {
      for (const client of clientsList) {
        if ('focus' in client) {
          client.navigate(targetUrl).catch(() => {});
          return client.focus();
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow(targetUrl);
      }
      return undefined;
    })
  );
});
