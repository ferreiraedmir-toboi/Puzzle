/** Sincronização offline-first: baixa os próximos 7 dias + histórico e grava em IndexedDB + Cache Storage. */

import {
  getMeta,
  getPuzzleBundle,
  listCachedPuzzleDates,
  savePuzzleBundle,
  setMeta,
} from './storage.js';
import { formatTimeHHMM } from './utils.js';

let resolvedDataBase = null;

async function fetchJsonWithBase(relPath) {
  const candidates = resolvedDataBase ? [resolvedDataBase] : ['./data', '../data'];
  let lastError = null;
  for (const base of candidates) {
    const url = `${base}/${relPath}`;
    try {
      const res = await fetch(url, { cache: 'no-cache' });
      if (res.ok) {
        resolvedDataBase = base;
        return { data: await res.json(), url };
      }
      lastError = new Error(`HTTP ${res.status} em ${url}`);
    } catch (err) {
      lastError = err;
    }
  }
  throw lastError || new Error(`Falha ao buscar ${relPath}`);
}

function notifySwPrefetch(urls) {
  try {
    if (navigator.serviceWorker && navigator.serviceWorker.controller) {
      navigator.serviceWorker.controller.postMessage({
        type: 'PREFETCH_DATA',
        urls,
      });
    }
  } catch (_e) {
    // Sem controller ainda (primeiro acesso)
  }
}

export async function syncPuzzlesOfflineFirst() {
  let indexData = null;
  let onlineSynced = false;

  if (navigator.onLine) {
    try {
      const { data, url } = await fetchJsonWithBase('index.json');
      indexData = data;
      await setMeta('index', indexData);

      const allItems = [...(indexData.upcoming || []), ...(indexData.history || [])];
      const urlsToPrefetch = [url];

      // Baixa todos os próximos 7 dias (prioridade máxima) e histórico recente em paralelo
      await Promise.all(
        allItems.map(async (item) => {
          try {
            const { data: bundle, url: bundleUrl } = await fetchJsonWithBase(`${item.date}.json`);
            await savePuzzleBundle(bundle);
            urlsToPrefetch.push(bundleUrl);
          } catch (_e) {
            // Mantém qualquer cópia local anterior
          }
        })
      );

      notifySwPrefetch(urlsToPrefetch);

      const nowIso = new Date().toISOString();
      await setMeta('lastSyncAt', nowIso);
      onlineSynced = true;
    } catch (_err) {
      indexData = await getMeta('index', null);
    }
  } else {
    indexData = await getMeta('index', null);
  }

  const lastSyncAt = await getMeta('lastSyncAt', null);
  const cachedDates = await listCachedPuzzleDates();

  return {
    online: navigator.onLine && onlineSynced,
    index: indexData,
    lastSyncHHMM: lastSyncAt ? formatTimeHHMM(new Date(lastSyncAt)) : null,
    cachedDates,
  };
}

export async function loadPuzzleForDate(dateStr) {
  // 1. Tenta IndexedDB (instantâneo e 100% offline)
  const cached = await getPuzzleBundle(dateStr);
  if (cached) return cached;

  // 2. Se online, busca e persiste imediatamente
  if (navigator.onLine) {
    try {
      const { data } = await fetchJsonWithBase(`${dateStr}.json`);
      await savePuzzleBundle(data);
      return data;
    } catch (_e) {
      return null;
    }
  }
  return null;
}
