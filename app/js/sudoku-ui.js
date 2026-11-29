/** Interface completa de Sudoku 9x9 otimizada para o polegar no iPhone. */

import { getProgress, saveProgress } from './storage.js';
import { haptic, showToast } from './utils.js';

const MAX_HINTS = 3;

export function createSudokuController({ onComplete, onStateChange }) {
  const boardEl = document.getElementById('sudoku-board');
  const keypadEl = document.getElementById('sudoku-keypad');
  const metaEl = document.getElementById('sudoku-meta');
  const hintsEl = document.getElementById('sudoku-hints-chip');
  const btnUndo = document.getElementById('sd-undo');
  const btnRedo = document.getElementById('sd-redo');
  const btnNotes = document.getElementById('sd-notes');
  const btnCheck = document.getElementById('sd-check');
  const btnHint = document.getElementById('sd-hint');
  const btnClear = document.getElementById('sd-clear');

  let currentDate = null;
  let puzzle = null; // { grid, solution, clues, max_technique_label }
  let values = [];   // 81 ints
  let notes = [];    // 81 arrays of ints
  let hinted = new Set();
  let errorCells = new Set();
  let selected = -1;
  let notesMode = false;
  let hintsUsed = 0;
  let elapsedSeconds = 0;
  let completed = false;
  let undoStack = [];
  let redoStack = [];

  function cloneState() {
    return {
      values: [...values],
      notes: notes.map((n) => [...n]),
    };
  }

  function pushUndo() {
    undoStack.push(cloneState());
    if (undoStack.length > 100) undoStack.shift();
    redoStack = [];
  }

  function persist() {
    if (!currentDate) return;
    saveProgress(currentDate, 'sudoku', {
      values,
      notes,
      hinted: [...hinted],
      hintsUsed,
      elapsedSeconds,
      completed,
    });
    if (onStateChange) onStateChange();
  }

  function isGiven(idx) {
    const r = Math.floor(idx / 9);
    const c = idx % 9;
    return puzzle.grid[r][c] !== 0;
  }

  function solutionAt(idx) {
    const r = Math.floor(idx / 9);
    const c = idx % 9;
    return puzzle.solution[r][c];
  }

  function sameUnit(a, b) {
    const ra = Math.floor(a / 9);
    const ca = a % 9;
    const rb = Math.floor(b / 9);
    const cb = b % 9;
    return (
      ra === rb ||
      ca === cb ||
      (Math.floor(ra / 3) === Math.floor(rb / 3) && Math.floor(ca / 3) === Math.floor(cb / 3))
    );
  }

  function clearPeerNotes(idx, digit) {
    for (let i = 0; i < 81; i += 1) {
      if (i !== idx && sameUnit(idx, i) && notes[i].includes(digit)) {
        notes[i] = notes[i].filter((d) => d !== digit);
      }
    }
  }

  function checkVictory() {
    if (completed) return;
    for (let i = 0; i < 81; i += 1) {
      if (values[i] !== solutionAt(i)) return;
    }
    completed = true;
    errorCells.clear();
    haptic('success');
    persist();
    showToast('🎉 Sudoku concluído! Parabéns!', 3200);
    if (onComplete) onComplete('sudoku', elapsedSeconds);
  }

  function applyDigit(digit) {
    if (!puzzle || selected < 0 || completed) return;
    if (isGiven(selected)) {
      haptic('tap');
      return;
    }
    errorCells.delete(selected);

    if (notesMode) {
      if (values[selected] !== 0) return;
      pushUndo();
      if (notes[selected].includes(digit)) {
        notes[selected] = notes[selected].filter((d) => d !== digit);
      } else {
        notes[selected] = [...notes[selected], digit].sort((a, b) => a - b);
      }
      haptic('tap');
      render();
      persist();
      return;
    }

    pushUndo();
    values[selected] = values[selected] === digit ? 0 : digit;
    if (values[selected] !== 0) {
      notes[selected] = [];
      clearPeerNotes(selected, values[selected]);
    }
    haptic('tap');
    render();
    persist();
    checkVictory();
  }

  function eraseSelected() {
    if (!puzzle || selected < 0 || completed) return;
    if (isGiven(selected)) {
      // Se tocou Limpar numa pista fixa ou nada preenchido, oferece reiniciar
      const hasUserInput = values.some((v, idx) => !isGiven(idx) && v !== 0);
      if (hasUserInput && window.confirm('Limpar todas as suas jogadas deste Sudoku?')) {
        pushUndo();
        for (let i = 0; i < 81; i += 1) {
          if (!isGiven(i)) {
            values[i] = 0;
            notes[i] = [];
          }
        }
        errorCells.clear();
        render();
        persist();
      }
      return;
    }
    if (values[selected] === 0 && notes[selected].length === 0) {
      const hasUserInput = values.some((v, idx) => !isGiven(idx) && v !== 0);
      if (hasUserInput && window.confirm('Limpar todas as suas jogadas deste Sudoku?')) {
        pushUndo();
        for (let i = 0; i < 81; i += 1) {
          if (!isGiven(i)) {
            values[i] = 0;
            notes[i] = [];
          }
        }
        errorCells.clear();
        render();
        persist();
      }
      return;
    }
    pushUndo();
    values[selected] = 0;
    notes[selected] = [];
    errorCells.delete(selected);
    haptic('tap');
    render();
    persist();
  }

  function renderKeypad() {
    const counts = new Array(10).fill(0);
    for (const v of values) {
      if (v >= 1 && v <= 9) counts[v] += 1;
    }

    keypadEl.innerHTML = '';
    for (let d = 1; d <= 9; d += 1) {
      const rem = Math.max(0, 9 - counts[d]);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `num-key${rem === 0 ? ' done-digit' : ''}`;
      btn.setAttribute('aria-label', `Número ${d}, faltam ${rem}`);
      btn.innerHTML = `<span>${d}</span><span class="num-key-rem">${rem === 0 ? '✓' : rem}</span>`;
      btn.addEventListener('click', () => applyDigit(d));
      keypadEl.appendChild(btn);
    }

    const delBtn = document.createElement('button');
    delBtn.type = 'button';
    delBtn.className = 'num-key';
    delBtn.setAttribute('aria-label', 'Apagar número da célula');
    delBtn.innerHTML = '<span>⌫</span><span class="num-key-rem">Apagar</span>';
    delBtn.addEventListener('click', () => {
      if (selected < 0 || isGiven(selected) || completed) return;
      if (values[selected] !== 0 || notes[selected].length > 0) {
        pushUndo();
        values[selected] = 0;
        notes[selected] = [];
        errorCells.delete(selected);
        haptic('tap');
        render();
        persist();
      }
    });
    keypadEl.appendChild(delBtn);
  }

  function render() {
    if (!puzzle) return;
    const selectedVal = selected >= 0 ? values[selected] : 0;

    boardEl.innerHTML = '';
    for (let i = 0; i < 81; i += 1) {
      const r = Math.floor(i / 9);
      const c = i % 9;
      const val = values[i];
      const cell = document.createElement('button');
      cell.type = 'button';
      cell.className = 'sd-cell';
      cell.dataset.row = String(r);
      cell.dataset.col = String(c);
      cell.setAttribute('role', 'gridcell');
      cell.setAttribute(
        'aria-label',
        `Linha ${r + 1}, coluna ${c + 1}, ${val ? `valor ${val}` : 'vazio'}${isGiven(i) ? ', fixo' : ''}`
      );

      if (isGiven(i)) cell.classList.add('given');
      else if (val !== 0) cell.classList.add('user');

      if (hinted.has(i)) cell.classList.add('hinted');
      if (errorCells.has(i)) cell.classList.add('error');

      if (i === selected) {
        cell.classList.add('selected');
      } else if (selected >= 0) {
        if (selectedVal !== 0 && val === selectedVal) {
          cell.classList.add('same-num');
        } else if (sameUnit(selected, i)) {
          cell.classList.add('peer');
        }
      }

      if (val !== 0) {
        cell.textContent = String(val);
      } else if (notes[i].length > 0) {
        const grid = document.createElement('div');
        grid.className = 'sd-notes';
        for (let d = 1; d <= 9; d += 1) {
          const sp = document.createElement('span');
          sp.textContent = notes[i].includes(d) ? String(d) : '';
          grid.appendChild(sp);
        }
        cell.appendChild(grid);
      }

      cell.addEventListener('click', () => {
        selected = i;
        haptic('tap');
        render();
      });

      boardEl.appendChild(cell);
    }

    const remHints = Math.max(0, MAX_HINTS - hintsUsed);
    hintsEl.textContent = completed ? 'Concluído ✓' : `Dicas: ${remHints}/${MAX_HINTS}`;
    metaEl.textContent = `${puzzle.clues} pistas • ${puzzle.max_technique_label || 'Solução única'}`;
    btnNotes.setAttribute('aria-pressed', String(notesMode));
    btnUndo.disabled = undoStack.length === 0;
    btnRedo.disabled = redoStack.length === 0;
    btnHint.disabled = completed || remHints === 0;

    renderKeypad();
  }

  btnUndo.addEventListener('click', () => {
    if (!undoStack.length || completed) return;
    redoStack.push(cloneState());
    const prev = undoStack.pop();
    values = prev.values;
    notes = prev.notes;
    errorCells.clear();
    haptic('tap');
    render();
    persist();
  });

  btnRedo.addEventListener('click', () => {
    if (!redoStack.length || completed) return;
    undoStack.push(cloneState());
    const next = redoStack.pop();
    values = next.values;
    notes = next.notes;
    errorCells.clear();
    haptic('tap');
    render();
    persist();
  });

  btnNotes.addEventListener('click', () => {
    notesMode = !notesMode;
    haptic('tap');
    render();
  });

  btnCheck.addEventListener('click', () => {
    if (!puzzle) return;
    errorCells.clear();
    let wrong = 0;
    for (let i = 0; i < 81; i += 1) {
      if (!isGiven(i) && values[i] !== 0 && values[i] !== solutionAt(i)) {
        errorCells.add(i);
        wrong += 1;
      }
    }
    if (wrong > 0) {
      haptic('error');
      showToast(`${wrong} ${wrong === 1 ? 'número incorreto marcado' : 'números incorretos marcados'}.`);
    } else {
      haptic('success');
      showToast('Tudo certo até agora!');
    }
    render();
  });

  btnHint.addEventListener('click', () => {
    if (!puzzle || completed) return;
    if (hintsUsed >= MAX_HINTS) {
      showToast('Você já usou todas as 3 dicas deste Sudoku.');
      return;
    }
    let target = selected;
    if (target < 0 || isGiven(target) || values[target] === solutionAt(target)) {
      target = values.findIndex((v, i) => !isGiven(i) && v !== solutionAt(i));
    }
    if (target < 0) return;

    pushUndo();
    const ans = solutionAt(target);
    values[target] = ans;
    notes[target] = [];
    clearPeerNotes(target, ans);
    hinted.add(target);
    errorCells.delete(target);
    selected = target;
    hintsUsed += 1;
    haptic('tap');
    render();
    persist();
    checkVictory();
  });

  btnClear.addEventListener('click', eraseSelected);

  // Suporte a teclado físico (desktop/iPad)
  window.addEventListener('keydown', (e) => {
    const view = document.getElementById('view-sudoku');
    if (!view || !view.classList.contains('active') || !puzzle) return;
    if (e.key >= '1' && e.key <= '9') {
      applyDigit(Number(e.key));
    } else if (e.key === 'Backspace' || e.key === 'Delete') {
      if (selected >= 0 && !isGiven(selected) && !completed) {
        pushUndo();
        values[selected] = 0;
        notes[selected] = [];
        render();
        persist();
      }
    } else if (e.key === 'n' || e.key === 'N') {
      notesMode = !notesMode;
      render();
    }
  });

  async function load(dateStr, sudokuData) {
    currentDate = dateStr;
    puzzle = sudokuData;
    errorCells.clear();
    undoStack = [];
    redoStack = [];
    notesMode = false;

    const saved = await getProgress(dateStr, 'sudoku');
    if (saved && Array.isArray(saved.values) && saved.values.length === 81) {
      values = saved.values;
      notes = Array.isArray(saved.notes) && saved.notes.length === 81
        ? saved.notes
        : Array.from({ length: 81 }, () => []);
      hinted = new Set(saved.hinted || []);
      hintsUsed = saved.hintsUsed || 0;
      elapsedSeconds = saved.elapsedSeconds || 0;
      completed = Boolean(saved.completed);
    } else {
      values = sudokuData.grid.flat();
      notes = Array.from({ length: 81 }, () => []);
      hinted = new Set();
      hintsUsed = 0;
      elapsedSeconds = 0;
      completed = false;
    }

    selected = values.findIndex((v) => v === 0);
    if (selected < 0) selected = 0;
    render();
  }

  return {
    load,
    tick() {
      if (puzzle && !completed) {
        elapsedSeconds += 1;
        if (elapsedSeconds % 5 === 0) persist();
      }
      return elapsedSeconds;
    },
    getElapsed: () => elapsedSeconds,
    isCompleted: () => completed,
  };
}
