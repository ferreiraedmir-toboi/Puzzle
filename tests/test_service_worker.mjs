/**
 * Testes automatizados do Service Worker (pré-cache do app shell, modo offline,
 * prefetch dos próximos 7 dias e eventos de Web Push / clique na notificação).
 */

import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';

const swPath = path.resolve(process.cwd(), 'app/sw.js');
const swSource = fs.readFileSync(swPath, 'utf-8');

function createSwSandbox({ online = true, fixtures = {} } = {}) {
  const listeners = new Map();
  const cacheMap = new Map();
  const shownNotifications = [];
  const openedWindows = [];
  let isOnline = online;

  function makeResponse(body, status = 200) {
    const text = typeof body === 'string' ? body : JSON.stringify(body);
    return {
      ok: status >= 200 && status < 300,
      status,
      body: text,
      clone() {
        return makeResponse(text, status);
      },
      async text() {
        return text;
      },
      async json() {
        return JSON.parse(text);
      },
    };
  }

  const caches = {
    async open(name) {
      if (!cacheMap.has(name)) cacheMap.set(name, new Map());
      const store = cacheMap.get(name);
      return {
        async addAll(urls) {
          for (const u of urls) {
            const res = await sandbox.fetch(u);
            if (!res.ok) throw new Error(`addAll falhou em ${u}`);
            store.set(u, res.clone());
          }
        },
        async put(req, res) {
          const key = typeof req === 'string' ? req : req.url;
          store.set(key, res.clone());
        },
        async match(req, opts = {}) {
          const rawKey = typeof req === 'string' ? req : req.url;
          if (store.has(rawKey)) return store.get(rawKey).clone();
          if (opts.ignoreSearch) {
            const noSearch = rawKey.split('?')[0];
            for (const [k, v] of store.entries()) {
              if (k.split('?')[0] === noSearch) return v.clone();
            }
          }
          return undefined;
        },
      };
    },
    async keys() {
      return [...cacheMap.keys()];
    },
    async delete(key) {
      return cacheMap.delete(key);
    },
  };

  const sandbox = {
    URL,
    Response: class MockResponse {
      constructor(body, init = {}) {
        this.body = body;
        this.status = init.status || 200;
        this.ok = this.status >= 200 && this.status < 300;
        this.headers = init.headers || {};
      }
      clone() {
        return new sandbox.Response(this.body, { status: this.status, headers: this.headers });
      }
      async text() {
        return String(this.body);
      }
      async json() {
        return JSON.parse(String(this.body));
      }
    },
    caches,
    async fetch(req) {
      if (!isOnline) {
        throw new TypeError('NetworkError: offline');
      }
      const url = typeof req === 'string' ? req : req.url;
      if (fixtures[url]) return makeResponse(fixtures[url], 200);
      return makeResponse(`OK:${url}`, 200);
    },
    self: null,
  };

  const selfObj = {
    location: {
      origin: 'https://example.github.io',
      href: 'https://example.github.io/puzzle-diario/sw.js',
    },
    registration: {
      scope: 'https://example.github.io/puzzle-diario/',
      async showNotification(title, opts) {
        shownNotifications.push({ title, opts });
      },
    },
    clients: {
      async claim() {},
      async matchAll() {
        return [];
      },
      async openWindow(url) {
        openedWindows.push(url);
      },
    },
    async skipWaiting() {},
    addEventListener(type, fn) {
      listeners.set(type, fn);
    },
  };

  sandbox.self = selfObj;
  vm.runInNewContext(swSource, sandbox, { filename: 'sw.js' });

  async function dispatchWaitUntil(type, extra = {}) {
    const fn = listeners.get(type);
    assert.ok(fn, `Listener '${type}' não registrado no SW`);
    const promises = [];
    let responded = null;
    fn({
      ...extra,
      waitUntil(p) {
        promises.push(Promise.resolve(p));
      },
      respondWith(p) {
        responded = Promise.resolve(p);
      },
    });
    await Promise.all(promises);
    return responded ? await responded : undefined;
  }

  return {
    cacheMap,
    shownNotifications,
    openedWindows,
    setOnline(v) {
      isOnline = v;
    },
    dispatchWaitUntil,
  };
}

test('Service Worker pré-cacheia app shell e serve completamente offline', async () => {
  const sw = createSwSandbox({ online: true });
  await sw.dispatchWaitUntil('install');
  await sw.dispatchWaitUntil('activate');

  // Simula modo avião (offline)
  sw.setOnline(false);

  const indexRes = await sw.dispatchWaitUntil('fetch', {
    request: {
      method: 'GET',
      mode: 'navigate',
      url: 'https://example.github.io/puzzle-diario/index.html',
    },
  });
  assert.equal(indexRes.status, 200);

  // Navegação com query string (?date=2026-11-29) vinda do push deve funcionar offline
  const deepRes = await sw.dispatchWaitUntil('fetch', {
    request: {
      method: 'GET',
      mode: 'navigate',
      url: 'https://example.github.io/puzzle-diario/?date=2026-11-29',
    },
  });
  assert.equal(deepRes.status, 200);
});

test('Service Worker faz prefetch de 7 dias e responde /data/*.json offline', async () => {
  const dayUrl = 'https://example.github.io/puzzle-diario/data/2026-11-29.json';
  const sw = createSwSandbox({
    online: true,
    fixtures: {
      [dayUrl]: { date: '2026-11-29', difficulty: { week: 1, level: 1 } },
    },
  });

  await sw.dispatchWaitUntil('install');
  await sw.dispatchWaitUntil('message', {
    data: {
      type: 'PREFETCH_DATA',
      urls: ['./data/2026-11-29.json'],
    },
  });

  // Desliga rede e solicita o JSON do dia
  sw.setOnline(false);
  const res = await sw.dispatchWaitUntil('fetch', {
    request: { method: 'GET', url: dayUrl },
  });
  assert.equal(res.status, 200);
  const json = await res.json();
  assert.equal(json.date, '2026-11-29');
});

test('Service Worker exibe notificação Web Push e abre o puzzle do dia ao clicar', async () => {
  const sw = createSwSandbox({ online: true });
  await sw.dispatchWaitUntil('push', {
    data: {
      json() {
        return {
          title: 'Puzzle Diário',
          body: '🧩 Seus passatempos de hoje estão prontos (Semana 10)',
          url: './?date=2027-01-31',
        };
      },
    },
  });

  assert.equal(sw.shownNotifications.length, 1);
  assert.match(sw.shownNotifications[0].opts.body, /Semana 10/);
  assert.equal(
    sw.shownNotifications[0].opts.data.url,
    'https://example.github.io/puzzle-diario/?date=2027-01-31'
  );

  let closed = false;
  await sw.dispatchWaitUntil('notificationclick', {
    notification: {
      close() {
        closed = true;
      },
      data: sw.shownNotifications[0].opts.data,
    },
  });
  assert.equal(closed, true);
  assert.deepEqual(sw.openedWindows, ['https://example.github.io/puzzle-diario/?date=2027-01-31']);
});
