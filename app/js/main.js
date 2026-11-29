/** Ponto de entrada principal do PWA Puzzle Diário. */

import { createCrosswordController } from './crossword-ui.js';
import { setupPushUI } from './push.js';
import {
  computeStats,
  getAllProgress,
  getMeta,
  getStorageEstimateText,
  listCachedPuzzleDates,
  requestStoragePersistence,
  setMeta,
} from './storage.js';
import { createSudokuController } from './sudoku-ui.js';
import { loadPuzzleForDate, syncPuzzlesOfflineFirst } from './sync.js';
import {
  formatDateShortPT,
  formatDuration,
  haptic,
  isStandalone,
  showToast,
  todayBRT,
} from './utils.js';

const state = {
  activeView: 'sudoku',
  currentDate: null,
  currentBundle: null,
  indexData: null,
  lastSyncHHMM: null,
  online: navigator.onLine,
};

const difficultyBadge = document.getElementById('difficulty-badge');
const dateDisplay = document.getElementById('date-display');
const timerDisplay = document.getElementById('timer-display');
const syncStatusEl = document.getElementById('sync-status');
const syncStatusText = document.getElementById('sync-status-text');
const storageInfoEl = document.getElementById('storage-info');
const onboardingModal = document.getElementById('onboarding-modal');
const safariBanner = document.getElementById('safari-install-banner');

let sudokuCtrl;
let crosswordCtrl;

function updateSyncStatusUI() {
  const isOnline = navigator.onLine;
  syncStatusEl.classList.toggle('offline', !isOnline);
  const modeLabel = isOnline ? 'Online' : 'Offline';
  const timePart = state.lastSyncHHMM ? `atualizado em ${state.lastSyncHHMM}` : 'aguardando sincronização';
  syncStatusText.textContent = `${modeLabel} • ${timePart}`;
}

function updateTimerUI() {
  if (state.activeView === 'sudoku' && sudokuCtrl) {
    timerDisplay.textContent = formatDuration(sudokuCtrl.getElapsed());
  } else if (state.activeView === 'crossword' && crosswordCtrl) {
    timerDisplay.textContent = formatDuration(crosswordCtrl.getElapsed());
  }
}

function switchView(viewName) {
  state.activeView = viewName;
  document.querySelectorAll('.view').forEach((v) => {
    v.classList.toggle('active', v.id === `view-${viewName}`);
  });
  document.querySelectorAll('.nav-btn').forEach((btn) => {
    const isAct = btn.dataset.view === viewName;
    btn.classList.toggle('active', isAct);
    if (isAct) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  });
  haptic('tap');
  updateTimerUI();
  if (viewName === 'history') renderHistoryView();
  if (viewName === 'settings') refreshStorageInfo();
}

async function refreshStorageInfo() {
  storageInfoEl.textContent = await getStorageEstimateText();
}

async function renderHistoryView() {
  const progressList = await getAllProgress();
  const cachedDates = await listCachedPuzzleDates();
  const today = todayBRT();
  const stats = computeStats(progressList, today);

  document.getElementById('stat-streak').textContent = String(stats.streak);
  document.getElementById('stat-completed').textContent = String(stats.completedCount);
  document.getElementById('stat-cached').textContent = String(cachedDates.length);

  const progMap = new Map(progressList.map((p) => [`${p.date}:${p.game}`, p]));

  const renderList = (containerId, items, emptyMsg) => {
    const el = document.getElementById(containerId);
    el.innerHTML = '';
    if (!items || items.length === 0) {
      el.innerHTML = `<p class="helper-text">${emptyMsg}</p>`;
      return;
    }
    for (const item of items) {
      const sd = progMap.get(`${item.date}:sudoku`);
      const cw = progMap.get(`${item.date}:crossword`);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `day-item${item.date === state.currentDate ? ' active-day' : ''}`;
      const isToday = item.date === today;
      const sdTime = sd && sd.completed ? `✓ ${formatDuration(sd.elapsedSeconds)}` : sd ? '…' : 'S';
      const cwTime = cw && cw.completed ? `✓ ${formatDuration(cw.elapsedSeconds)}` : cw ? '…' : 'C';

      btn.innerHTML = `
        <div class="day-item-main">
          <span class="day-item-title">${formatDateShortPT(item.date)}${isToday ? ' (Hoje)' : ''}</span>
          <span class="day-item-sub">${item.label || `Semana ${item.week} • Nível ${item.level}`}</span>
        </div>
        <div class="day-badges">
          <span class="${sd && sd.completed ? 'badge-done' : 'badge-open'}">Sudoku ${sdTime}</span>
          <span class="${cw && cw.completed ? 'badge-done' : 'badge-open'}">Cruz. ${cwTime}</span>
        </div>
      `;
      btn.addEventListener('click', async () => {
        await openDate(item.date);
        switchView('sudoku');
      });
      el.appendChild(btn);
    }
  };

  const upcoming = (state.indexData && state.indexData.upcoming) || [];
  const history = (state.indexData && state.indexData.history) || [];

  // Se não há index.json ainda mas existem datas no IndexedDB, monta lista mínima
  if (upcoming.length === 0 && cachedDates.length > 0) {
    const fallbackItems = cachedDates.map((d) => ({ date: d, label: 'Salvo offline' }));
    renderList('upcoming-list', fallbackItems, 'Nenhum puzzle offline ainda.');
  } else {
    renderList('upcoming-list', upcoming, 'Abra online para baixar os próximos 7 dias.');
  }
  renderList('history-list', history, 'O histórico de 14 dias aparecerá conforme os dias passam.');
}

async function openDate(dateStr) {
  const bundle = await loadPuzzleForDate(dateStr);
  if (!bundle) {
    showToast(`Puzzle de ${dateStr} não disponível offline.`);
    return false;
  }
  state.currentDate = dateStr;
  state.currentBundle = bundle;
  const diff = bundle.difficulty || { week: 1, level: 1, label: 'Semana 1 • Nível 1' };
  difficultyBadge.textContent = diff.label || `Semana ${diff.week} • Nível ${diff.level}`;
  dateDisplay.textContent = formatDateShortPT(dateStr);

  await sudokuCtrl.load(dateStr, bundle.sudoku);
  await crosswordCtrl.load(dateStr, bundle.crossword);
  updateTimerUI();
  return true;
}

async function pickInitialDate() {
  const params = new URLSearchParams(window.location.search);
  const queryDate = params.get('date');
  const today = todayBRT();
  const cached = await listCachedPuzzleDates();

  const candidates = [];
  if (queryDate) candidates.push(queryDate);
  candidates.push(today);
  if (state.indexData && state.indexData.today) candidates.push(state.indexData.today);
  if (state.indexData && state.indexData.upcoming && state.indexData.upcoming.length) {
    candidates.push(state.indexData.upcoming[0].date);
  }
  if (cached.length) candidates.push(cached[0]);

  for (const d of candidates) {
    if (d && (await openDate(d))) return;
  }
  difficultyBadge.textContent = 'Sem puzzles baixados';
  showToast('Conecte-se à internet uma vez para baixar os 7 dias.');
}

async function setupTheme() {
  const savedTheme = await getMeta('theme', 'auto');
  const apply = (mode) => {
    if (mode === 'light' || mode === 'dark') {
      document.documentElement.setAttribute('data-theme', mode);
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
    const ico = document.getElementById('theme-icon');
    ico.textContent = mode === 'dark' ? '☾' : mode === 'light' ? '☀' : '◐';
  };
  apply(savedTheme);

  let mode = savedTheme;
  document.getElementById('btn-theme').addEventListener('click', async () => {
    mode = mode === 'auto' ? 'dark' : mode === 'dark' ? 'light' : 'auto';
    apply(mode);
    await setMeta('theme', mode);
    showToast(`Tema: ${mode === 'auto' ? 'Automático' : mode === 'dark' ? 'Escuro' : 'Claro'}`);
  });
}

async function setupOnboarding() {
  const standalone = isStandalone();
  if (standalone) {
    safariBanner.classList.add('hidden');
    onboardingModal.classList.add('hidden');
    return;
  }

  safariBanner.classList.remove('hidden');
  const seen = await getMeta('onboardingSeen', false);
  if (!seen) {
    onboardingModal.classList.remove('hidden');
  }

  const openModal = () => onboardingModal.classList.remove('hidden');
  const closeModal = async () => {
    onboardingModal.classList.add('hidden');
    await setMeta('onboardingSeen', true);
  };

  document.getElementById('btn-open-onboarding').addEventListener('click', openModal);
  const btn2 = document.getElementById('btn-show-onboarding-2');
  if (btn2) btn2.addEventListener('click', openModal);
  document.getElementById('btn-close-onboarding').addEventListener('click', closeModal);
  onboardingModal.addEventListener('click', (e) => {
    if (e.target === onboardingModal) closeModal();
  });
}

async function registerServiceWorker() {
  if (!('serviceWorker' in navigator)) return;
  try {
    await navigator.serviceWorker.register('./sw.js', { scope: './' });
  } catch (_e) {
    // Em file:// ou contextos sem SW, o app continua usando IndexedDB
  }
}

async function performSync(showFeedback = false) {
  const res = await syncPuzzlesOfflineFirst();
  state.indexData = res.index;
  state.lastSyncHHMM = res.lastSyncHHMM;
  state.online = res.online;
  updateSyncStatusUI();
  if (showFeedback) {
    showToast(
      res.online
        ? `Sincronizado! ${res.cachedDates.length} dias salvos offline.`
        : 'Modo offline: usando puzzles já salvos.'
    );
  }
  return res;
}

async function bootstrap() {
  sudokuCtrl = createSudokuController({
    onComplete: () => renderHistoryView(),
    onStateChange: () => {},
  });
  crosswordCtrl = createCrosswordController({
    onComplete: () => renderHistoryView(),
    onStateChange: () => {},
  });

  document.querySelectorAll('.nav-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });

  document.getElementById('btn-sync-now').addEventListener('click', async () => {
    await performSync(true);
    await renderHistoryView();
  });

  document.getElementById('btn-force-sync').addEventListener('click', async () => {
    await performSync(true);
    await refreshStorageInfo();
  });

  document.getElementById('btn-request-persist').addEventListener('click', async () => {
    const res = await requestStoragePersistence();
    await refreshStorageInfo();
    showToast(res.persisted ? 'Armazenamento persistente ativado!' : 'Persistência solicitada ao sistema.');
  });

  window.addEventListener('online', async () => {
    updateSyncStatusUI();
    await performSync(false);
  });
  window.addEventListener('offline', () => {
    updateSyncStatusUI();
    showToast('Sem internet — continuando no modo offline.');
  });

  await registerServiceWorker();
  requestStoragePersistence();
  await setupTheme();
  await setupOnboarding();

  await performSync(false);
  await pickInitialDate();
  setupPushUI(() => state.indexData);
  await refreshStorageInfo();

  // Cronômetro ativo apenas quando aba está visível e em um jogo
  setInterval(() => {
    if (document.visibilityState !== 'visible') return;
    if (state.activeView === 'sudoku') {
      sudokuCtrl.tick();
      updateTimerUI();
    } else if (state.activeView === 'crossword') {
      crosswordCtrl.tick();
      updateTimerUI();
    }
  }, 1000);
}

bootstrap();
