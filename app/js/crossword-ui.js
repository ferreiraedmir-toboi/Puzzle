/** Interface completa de Palavras Cruzadas PT-BR com teclado próprio na tela (sem teclado iOS). */

import { getProgress, saveProgress } from './storage.js';
import { haptic, showToast } from './utils.js';

const KB_ROWS = [
  ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'],
  ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L'],
  ['DIR', 'Z', 'X', 'C', 'V', 'B', 'N', 'M', 'DEL'],
];

export function createCrosswordController({ onComplete, onStateChange }) {
  const boardEl = document.getElementById('crossword-board');
  const kbEl = document.getElementById('cw-keyboard');
  const clueCodeEl = document.getElementById('cw-clue-code');
  const clueTextEl = document.getElementById('cw-clue-text');
  const btnPrevClue = document.getElementById('cw-prev-clue');
  const btnNextClue = document.getElementById('cw-next-clue');
  const btnClueBanner = document.getElementById('cw-clue-banner');
  const btnCluesModal = document.getElementById('cw-clues-btn');
  const btnCheck = document.getElementById('cw-check');
  const btnRevealLetter = document.getElementById('cw-reveal-letter');
  const btnRevealWord = document.getElementById('cw-reveal-word');
  const btnClear = document.getElementById('cw-clear');

  const cluesModal = document.getElementById('clues-modal');
  const btnCloseClues = document.getElementById('btn-close-clues');
  const listAcrossEl = document.getElementById('clues-list-across');
  const listDownEl = document.getElementById('clues-list-down');

  let currentDate = null;
  let puzzle = null;
  let userGrid = [];       // rows x cols de '' ou 'A'-'Z'
  let revealedCells = new Set();
  let errorCells = new Set();
  let selectedR = 0;
  let selectedC = 0;
  let direction = 'across'; // 'across' | 'down'
  let elapsedSeconds = 0;
  let completed = false;

  const keyOf = (r, c) => `${r},${c}`;

  function isBlack(r, c) {
    return puzzle.grid[r][c] === '#';
  }

  function allCluesOrdered() {
    if (!puzzle) return [];
    return [
      ...puzzle.across.map((e) => ({ ...e, dir: 'across' })),
      ...puzzle.down.map((e) => ({ ...e, dir: 'down' })),
    ];
  }

  function findEntryAt(r, c, dir) {
    const list = dir === 'across' ? puzzle.across : puzzle.down;
    for (const e of list) {
      if (dir === 'across') {
        if (e.row === r && c >= e.col && c < e.col + e.length) return e;
      } else {
        if (e.col === c && r >= e.row && r < e.row + e.length) return e;
      }
    }
    return null;
  }

  function activeEntry() {
    if (!puzzle) return null;
    const direct = findEntryAt(selectedR, selectedC, direction);
    if (direct) return { ...direct, dir: direction };
    const alt = direction === 'across' ? 'down' : 'across';
    const other = findEntryAt(selectedR, selectedC, alt);
    if (other) {
      direction = alt;
      return { ...other, dir: alt };
    }
    return null;
  }

  function entryCells(entry) {
    if (!entry) return [];
    const cells = [];
    for (let k = 0; k < entry.length; k += 1) {
      cells.push({
        r: entry.dir === 'across' ? entry.row : entry.row + k,
        c: entry.dir === 'across' ? entry.col + k : entry.col,
      });
    }
    return cells;
  }

  function persist() {
    if (!currentDate) return;
    saveProgress(currentDate, 'crossword', {
      userGrid,
      revealed: [...revealedCells],
      elapsedSeconds,
      completed,
    });
    if (onStateChange) onStateChange();
  }

  function checkVictory() {
    if (completed || !puzzle) return;
    for (let r = 0; r < puzzle.rows; r += 1) {
      for (let c = 0; c < puzzle.cols; c += 1) {
        if (isBlack(r, c)) continue;
        if (userGrid[r][c] !== puzzle.grid[r][c]) return;
      }
    }
    completed = true;
    errorCells.clear();
    haptic('success');
    persist();
    showToast('🎉 Palavras Cruzadas concluídas!', 3200);
    if (onComplete) onComplete('crossword', elapsedSeconds);
  }

  function toggleDirection() {
    if (!puzzle) return;
    const alt = direction === 'across' ? 'down' : 'across';
    if (findEntryAt(selectedR, selectedC, alt)) {
      direction = alt;
      haptic('tap');
      render();
    }
  }

  function selectCell(r, c) {
    if (!puzzle || isBlack(r, c)) return;
    if (r === selectedR && c === selectedC) {
      toggleDirection();
      return;
    }
    selectedR = r;
    selectedC = c;
    if (!findEntryAt(r, c, direction)) {
      const alt = direction === 'across' ? 'down' : 'across';
      if (findEntryAt(r, c, alt)) direction = alt;
    }
    haptic('tap');
    render();
  }

  function jumpToEntry(entry) {
    if (!entry) return;
    direction = entry.dir;
    const cells = entryCells(entry);
    const firstEmpty = cells.find(({ r, c }) => !userGrid[r][c]);
    const target = firstEmpty || cells[0];
    selectedR = target.r;
    selectedC = target.c;
    render();
  }

  function stepClue(delta) {
    const ordered = allCluesOrdered();
    if (!ordered.length) return;
    const cur = activeEntry();
    let idx = cur
      ? ordered.findIndex((x) => x.number === cur.number && x.dir === cur.dir)
      : 0;
    idx = (idx + delta + ordered.length) % ordered.length;
    haptic('tap');
    jumpToEntry(ordered[idx]);
  }

  function inputLetter(letter) {
    if (!puzzle || completed) return;
    if (isBlack(selectedR, selectedC)) return;

    userGrid[selectedR][selectedC] = letter;
    errorCells.delete(keyOf(selectedR, selectedC));
    haptic('tap');

    // Auto-avanço inteligente dentro da palavra ativa
    const cur = activeEntry();
    if (cur) {
      const cells = entryCells(cur);
      const pos = cells.findIndex(({ r, c }) => r === selectedR && c === selectedC);
      // Prefere a próxima célula vazia à frente; se todas preenchidas, apenas avança 1 casa
      let next = null;
      for (let i = pos + 1; i < cells.length; i += 1) {
        if (!userGrid[cells[i].r][cells[i].c]) {
          next = cells[i];
          break;
        }
      }
      if (!next && pos + 1 < cells.length) {
        next = cells[pos + 1];
      }
      if (next) {
        selectedR = next.r;
        selectedC = next.c;
      }
    }

    render();
    persist();
    checkVictory();
  }

  function handleBackspace() {
    if (!puzzle || completed) return;
    const cur = activeEntry();
    if (userGrid[selectedR][selectedC]) {
      userGrid[selectedR][selectedC] = '';
      errorCells.delete(keyOf(selectedR, selectedC));
    } else if (cur) {
      const cells = entryCells(cur);
      const pos = cells.findIndex(({ r, c }) => r === selectedR && c === selectedC);
      if (pos > 0) {
        const prev = cells[pos - 1];
        selectedR = prev.r;
        selectedC = prev.c;
        userGrid[selectedR][selectedC] = '';
        errorCells.delete(keyOf(selectedR, selectedC));
      }
    }
    haptic('tap');
    render();
    persist();
  }

  function renderKeyboard() {
    kbEl.innerHTML = '';
    for (const row of KB_ROWS) {
      const rowEl = document.createElement('div');
      rowEl.className = 'kb-row';
      for (const key of row) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'kb-key';
        if (key === 'DIR') {
          btn.classList.add('kb-wide');
          btn.textContent = direction === 'across' ? '→ H' : '↓ V';
          btn.setAttribute('aria-label', 'Alternar direção horizontal ou vertical');
          btn.addEventListener('click', toggleDirection);
        } else if (key === 'DEL') {
          btn.classList.add('kb-wide');
          btn.textContent = '⌫';
          btn.setAttribute('aria-label', 'Apagar letra');
          btn.addEventListener('click', handleBackspace);
        } else {
          btn.textContent = key;
          btn.setAttribute('aria-label', `Letra ${key}`);
          btn.addEventListener('click', () => inputLetter(key));
        }
        rowEl.appendChild(btn);
      }
      kbEl.appendChild(rowEl);
    }
  }

  function renderCluesModal() {
    if (!puzzle) return;
    const cur = activeEntry();

    const fillList = (ul, items, dir) => {
      ul.innerHTML = '';
      for (const e of items) {
        const li = document.createElement('li');
        const btn = document.createElement('button');
        btn.type = 'button';
        if (cur && cur.dir === dir && cur.number === e.number) {
          btn.classList.add('active-clue');
        }
        btn.innerHTML = `<strong>${e.number}${dir === 'across' ? 'H' : 'V'}</strong> (${e.length}) — ${e.clue}`;
        btn.addEventListener('click', () => {
          cluesModal.classList.add('hidden');
          jumpToEntry({ ...e, dir });
        });
        li.appendChild(btn);
        ul.appendChild(li);
      }
    };

    fillList(listAcrossEl, puzzle.across, 'across');
    fillList(listDownEl, puzzle.down, 'down');
  }

  function render() {
    if (!puzzle) return;
    const cur = activeEntry();
    const activeSet = new Set(entryCells(cur).map(({ r, c }) => keyOf(r, c)));

    if (cur) {
      clueCodeEl.textContent = `${cur.number}${cur.dir === 'across' ? 'H' : 'V'}`;
      clueTextEl.textContent = `${cur.clue} (${cur.length} letras)`;
    } else {
      clueCodeEl.textContent = '—';
      clueTextEl.textContent = 'Toque em uma casa para jogar';
    }

    boardEl.style.gridTemplateColumns = `repeat(${puzzle.cols}, 1fr)`;
    boardEl.style.aspectRatio = `${puzzle.cols} / ${puzzle.rows}`;
    boardEl.innerHTML = '';

    for (let r = 0; r < puzzle.rows; r += 1) {
      for (let c = 0; c < puzzle.cols; c += 1) {
        if (isBlack(r, c)) {
          const blk = document.createElement('div');
          blk.className = 'cw-cell black';
          blk.setAttribute('aria-hidden', 'true');
          boardEl.appendChild(blk);
          continue;
        }
        const cell = document.createElement('button');
        cell.type = 'button';
        cell.className = 'cw-cell';
        cell.setAttribute('role', 'gridcell');
        const val = userGrid[r][c];
        const num = puzzle.numbers[r][c];
        cell.setAttribute(
          'aria-label',
          `Linha ${r + 1}, coluna ${c + 1}${num ? `, início ${num}` : ''}, ${val ? `letra ${val}` : 'vazia'}`
        );

        const k = keyOf(r, c);
        if (r === selectedR && c === selectedC) cell.classList.add('selected');
        else if (activeSet.has(k)) cell.classList.add('in-word');

        if (revealedCells.has(k)) cell.classList.add('revealed');
        if (errorCells.has(k)) cell.classList.add('error');

        if (num > 0) {
          const numEl = document.createElement('span');
          numEl.className = 'cw-num';
          numEl.textContent = String(num);
          cell.appendChild(numEl);
        }
        if (val) {
          const chEl = document.createElement('span');
          chEl.textContent = val;
          cell.appendChild(chEl);
        }

        cell.addEventListener('click', () => selectCell(r, c));
        boardEl.appendChild(cell);
      }
    }

    renderKeyboard();
  }

  btnPrevClue.addEventListener('click', () => stepClue(-1));
  btnNextClue.addEventListener('click', () => stepClue(1));
  btnClueBanner.addEventListener('click', toggleDirection);

  btnCluesModal.addEventListener('click', () => {
    renderCluesModal();
    cluesModal.classList.remove('hidden');
  });
  btnCloseClues.addEventListener('click', () => cluesModal.classList.add('hidden'));
  cluesModal.addEventListener('click', (e) => {
    if (e.target === cluesModal) cluesModal.classList.add('hidden');
  });

  btnCheck.addEventListener('click', () => {
    if (!puzzle) return;
    errorCells.clear();
    let wrong = 0;
    for (let r = 0; r < puzzle.rows; r += 1) {
      for (let c = 0; c < puzzle.cols; c += 1) {
        if (isBlack(r, c)) continue;
        if (userGrid[r][c] && userGrid[r][c] !== puzzle.grid[r][c]) {
          errorCells.add(keyOf(r, c));
          wrong += 1;
        }
      }
    }
    if (wrong > 0) {
      haptic('error');
      showToast(`${wrong} ${wrong === 1 ? 'letra incorreta' : 'letras incorretas'}.`);
    } else {
      haptic('success');
      showToast('Todas as letras preenchidas estão corretas!');
    }
    render();
  });

  btnRevealLetter.addEventListener('click', () => {
    if (!puzzle || completed || isBlack(selectedR, selectedC)) return;
    userGrid[selectedR][selectedC] = puzzle.grid[selectedR][selectedC];
    revealedCells.add(keyOf(selectedR, selectedC));
    errorCells.delete(keyOf(selectedR, selectedC));
    haptic('tap');
    render();
    persist();
    checkVictory();
  });

  btnRevealWord.addEventListener('click', () => {
    const cur = activeEntry();
    if (!cur || completed) return;
    for (const { r, c } of entryCells(cur)) {
      userGrid[r][c] = puzzle.grid[r][c];
      revealedCells.add(keyOf(r, c));
      errorCells.delete(keyOf(r, c));
    }
    haptic('tap');
    showToast(`Palavra revelada: ${cur.display}`);
    render();
    persist();
    checkVictory();
  });

  btnClear.addEventListener('click', () => {
    if (!puzzle) return;
    if (!window.confirm('Limpar todas as letras das Palavras Cruzadas?')) return;
    userGrid = Array.from({ length: puzzle.rows }, () => Array(puzzle.cols).fill(''));
    revealedCells.clear();
    errorCells.clear();
    completed = false;
    render();
    persist();
  });

  // Teclado físico opcional (desktop/iPad)
  window.addEventListener('keydown', (e) => {
    const view = document.getElementById('view-crossword');
    if (!view || !view.classList.contains('active') || !puzzle) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (/^[a-zA-Z]$/.test(e.key)) {
      inputLetter(e.key.toUpperCase());
    } else if (e.key === 'Backspace') {
      handleBackspace();
    } else if (e.key === ' ') {
      e.preventDefault();
      toggleDirection();
    }
  });

  async function load(dateStr, cwData) {
    currentDate = dateStr;
    puzzle = cwData;
    errorCells.clear();

    const saved = await getProgress(dateStr, 'crossword');
    if (
      saved &&
      Array.isArray(saved.userGrid) &&
      saved.userGrid.length === cwData.rows &&
      saved.userGrid[0].length === cwData.cols
    ) {
      userGrid = saved.userGrid;
      revealedCells = new Set(saved.revealed || []);
      elapsedSeconds = saved.elapsedSeconds || 0;
      completed = Boolean(saved.completed);
    } else {
      userGrid = Array.from({ length: cwData.rows }, () => Array(cwData.cols).fill(''));
      revealedCells = new Set();
      elapsedSeconds = 0;
      completed = false;
    }

    const first = cwData.across[0] || cwData.down[0];
    if (first) {
      direction = cwData.across[0] ? 'across' : 'down';
      selectedR = first.row;
      selectedC = first.col;
    }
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
