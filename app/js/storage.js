/** Persistência local em IndexedDB: puzzles offline, progresso, histórico, streak e tempo. */

const DB_NAME = 'puzzle-diario-db';
const DB_VERSION = 1;

let dbPromise = null;

function openDB() {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains('puzzles')) {
        db.createObjectStore('puzzles', { keyPath: 'date' });
      }
      if (!db.objectStoreNames.contains('progress')) {
        db.createObjectStore('progress', { keyPath: 'id' });
      }
      if (!db.objectStoreNames.contains('meta')) {
        db.createObjectStore('meta', { keyPath: 'key' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return dbPromise;
}

async function runTx(storeName, mode, fn) {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, mode);
    const store = tx.objectStore(storeName);
    const result = fn(store);
    tx.oncomplete = () => resolve(result && 'result' in result ? result.result : result);
    tx.onerror = () => reject(tx.error);
  });
}

export async function savePuzzleBundle(bundle) {
  if (!bundle || !bundle.date) return;
  await runTx('puzzles', 'readwrite', (store) => store.put(bundle));
}

export async function getPuzzleBundle(dateStr) {
  return runTx('puzzles', 'readonly', (store) => store.get(dateStr));
}

export async function listCachedPuzzleDates() {
  const all = await runTx('puzzles', 'readonly', (store) => store.getAllKeys());
  return (all || []).sort();
}

export async function saveProgress(dateStr, game, data) {
  const record = {
    id: `${dateStr}:${game}`,
    date: dateStr,
    game,
    ...data,
    updatedAt: Date.now(),
  };
  await runTx('progress', 'readwrite', (store) => store.put(record));
  return record;
}

export async function getProgress(dateStr, game) {
  return runTx('progress', 'readonly', (store) => store.get(`${dateStr}:${game}`));
}

export async function getAllProgress() {
  return (await runTx('progress', 'readonly', (store) => store.getAll())) || [];
}

export async function setMeta(key, value) {
  await runTx('meta', 'readwrite', (store) => store.put({ key, value }));
}

export async function getMeta(key, fallback = null) {
  const row = await runTx('meta', 'readonly', (store) => store.get(key));
  return row ? row.value : fallback;
}

export async function requestStoragePersistence() {
  try {
    if (!navigator.storage || !navigator.storage.persist) {
      return { supported: false, persisted: false };
    }
    const already = navigator.storage.persisted ? await navigator.storage.persisted() : false;
    if (already) return { supported: true, persisted: true };
    const granted = await navigator.storage.persist();
    await setMeta('storagePersisted', granted);
    return { supported: true, persisted: granted };
  } catch (_e) {
    return { supported: false, persisted: false };
  }
}

export async function getStorageEstimateText() {
  try {
    const persisted = navigator.storage && navigator.storage.persisted ? await navigator.storage.persisted() : false;
    const est = navigator.storage && navigator.storage.estimate ? await navigator.storage.estimate() : null;
    const usedKb = est && est.usage ? Math.round(est.usage / 1024) : 0;
    const status = persisted ? 'Armazenamento persistente ativo' : 'Persistência não garantida pelo iOS';
    return `${status} • ~${usedKb} KB usados localmente. Os próximos 7 dias são rebaixados sempre que o app abre online.`;
  } catch (_e) {
    return 'Armazenamento local ativo em IndexedDB + Cache Storage.';
  }
}

export function computeStats(progressList, todayStr) {
  const completedSet = new Set();
  let completedCount = 0;

  for (const p of progressList) {
    if (p.completed) {
      completedCount += 1;
      completedSet.add(p.date);
    }
  }

  // Calcula streak de dias consecutivos até hoje (ou ontem, se hoje ainda não concluiu)
  const addDays = (iso, delta) => {
    const [y, m, d] = iso.split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d + delta));
    return dt.toISOString().slice(0, 10);
  };

  let streak = 0;
  let cursor = completedSet.has(todayStr) ? todayStr : addDays(todayStr, -1);
  while (completedSet.has(cursor)) {
    streak += 1;
    cursor = addDays(cursor, -1);
  }

  return { streak, completedCount };
}
