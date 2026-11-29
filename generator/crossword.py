"""Gerador e validador de Palavras Cruzadas em Português do Brasil (PT-BR).

Características:
- Apenas palavras reais do léxico aberto PT-BR (`lexicon_ptbr.py`).
- Grade sem acentos (A-Z maiúsculas); dicas em PT-BR com acentuação correta.
- Dificuldade progressiva controlada por 4 eixos:
  1. Tamanho da grade (7x7 até 11x11)
  2. Comprimento médio das palavras
  3. Raridade do vocabulário (comum / intermediário / culto)
  4. Indireção das dicas (direta / média / indireta)
- Validação rigorosa:
  - Todas as interseções coincidem letra a letra;
  - Nenhuma "palavra fantasma" adjacente de 2+ letras fora da lista oficial;
  - Todas as células brancas formam um único componente conexo;
  - Nenhuma palavra repetida;
  - Hash SHA-256 único para não repetir puzzles.
"""

from __future__ import annotations

from collections import deque
import hashlib
import random
from typing import Any

from .difficulty import DifficultyProfile
from .lexicon_ptbr import LEXICON, LexiconEntry


def crossword_hash(grid: list[list[str | None]]) -> str:
    rows = ["".join(ch if ch is not None else "#" for ch in row) for row in grid]
    raw = "|".join(rows)
    return hashlib.sha256(f"crossword:{raw}".encode("utf-8")).hexdigest()[:16]


def _pick_clue(entry: LexiconEntry, clue_weights: tuple[float, float, float], rng: random.Random) -> tuple[str, str]:
    r = rng.random()
    p1, p2, _ = clue_weights
    if r < p1:
        return entry.clue_direct, "direta"
    if r < p1 + p2:
        return entry.clue_medium, "moderada"
    return entry.clue_indirect, "indireta"


def _entry_weight(entry: LexiconEntry, profile: DifficultyProfile) -> float:
    # Normaliza pelo tamanho aproximado de cada faixa de raridade no léxico
    rarity_w = profile.crossword_rarity_weights[entry.rarity - 1]
    if rarity_w <= 0:
        return 0.001
    # Boost de raridade para compensar maior quantidade de palavras comuns (raridade 1) no léxico
    rarity_boost = {1: 1.0, 2: 2.2, 3: 4.5}[entry.rarity]
    # Proximidade ao comprimento médio alvo
    len_dist = abs(len(entry.word) - profile.crossword_target_avg_len)
    len_w = 1.0 / (1.0 + 0.65 * (len_dist ** 1.3))
    return (rarity_w * rarity_boost) * len_w


def _can_place(
    board: list[list[str | None]],
    size: int,
    word: str,
    row: int,
    col: int,
    direction: str,
    require_intersection: bool,
) -> int:
    """Verifica se `word` cabe legalmente em (row, col, direction) sem criar adjacências inválidas.

    Retorna o número de interseções (>= 0), ou -1 se inválido.
    """
    length = len(word)
    dr, dc = (0, 1) if direction == "across" else (1, 0)
    pr, pc = (1, 0) if direction == "across" else (0, 1)  # perpendicular

    end_r = row + dr * (length - 1)
    end_c = col + dc * (length - 1)
    if row < 0 or col < 0 or end_r >= size or end_c >= size:
        return -1

    # Célula imediatamente antes e depois da palavra deve estar vazia ou fora da grade
    before_r, before_c = row - dr, col - dc
    if 0 <= before_r < size and 0 <= before_c < size and board[before_r][before_c] is not None:
        return -1
    after_r, after_c = end_r + dr, end_c + dc
    if 0 <= after_r < size and 0 <= after_c < size and board[after_r][after_c] is not None:
        return -1

    intersections = 0
    for k, ch in enumerate(word):
        r = row + dr * k
        c = col + dc * k
        existing = board[r][c]
        if existing is not None:
            if existing != ch:
                return -1
            intersections += 1
        else:
            # Se a célula está vazia, não pode encostar lateralmente em letras já existentes
            # (senão criaria palavras perpendiculares de 2+ letras não autorizadas).
            for side in (-1, 1):
                nr, nc = r + pr * side, c + pc * side
                if 0 <= nr < size and 0 <= nc < size and board[nr][nc] is not None:
                    return -1

    if require_intersection and intersections == 0:
        return -1
    if intersections == length:
        # Sobrepõe completamente uma palavra já colocada
        return -1
    return intersections


def _place_word(
    board: list[list[str | None]],
    word: str,
    row: int,
    col: int,
    direction: str,
) -> None:
    dr, dc = (0, 1) if direction == "across" else (1, 0)
    for k, ch in enumerate(word):
        board[row + dr * k][col + dc * k] = ch


def _crop_board(
    board: list[list[str | None]],
    placed: list[tuple[LexiconEntry, int, int, str]],
) -> tuple[list[list[str | None]], list[tuple[LexiconEntry, int, int, str]]]:
    """Remove margens inteiramente pretas mantendo a grade compacta."""
    rows_used = [r for r, row in enumerate(board) if any(ch is not None for ch in row)]
    cols_used = [c for c in range(len(board[0])) if any(board[r][c] is not None for r in range(len(board)))]
    min_r, max_r = min(rows_used), max(rows_used)
    min_c, max_c = min(cols_used), max(cols_used)

    cropped = [
        [board[r][c] for c in range(min_c, max_c + 1)]
        for r in range(min_r, max_r + 1)
    ]
    shifted = [(e, r - min_r, c - min_c, d) for e, r, c, d in placed]
    return cropped, shifted


def _build_single_attempt(
    profile: DifficultyProfile,
    rng: random.Random,
    entries_pool: list[LexiconEntry],
) -> tuple[list[list[str | None]], list[tuple[LexiconEntry, int, int, str]]] | None:
    size = profile.crossword_grid_size
    target_words = profile.crossword_target_words

    # Filtra palavras que cabem na grade
    eligible = [e for e in entries_pool if 3 <= len(e.word) <= size]
    if len(eligible) < target_words:
        return None

    weights = [_entry_weight(e, profile) for e in eligible]

    # Ordena candidatas por sorteio ponderado (sem reposição)
    ordered_candidates: list[LexiconEntry] = []
    pool = list(zip(eligible, weights))
    # Sort key usando chave exponencial (Efraimidis-Spirakis weighted shuffle)
    scored = sorted(
        pool,
        key=lambda item: rng.random() ** (1.0 / max(item[1], 1e-6)),
        reverse=True,
    )
    ordered_candidates = [e for e, _ in scored]

    board: list[list[str | None]] = [[None] * size for _ in range(size)]
    placed: list[tuple[LexiconEntry, int, int, str]] = []
    used_words: set[str] = set()

    # Coloca primeira palavra próxima ao centro (preferencialmente de bom tamanho para âncora)
    anchor_choices = [e for e in ordered_candidates[:40] if len(e.word) >= min(5, size)]
    first = anchor_choices[0] if anchor_choices else ordered_candidates[0]
    first_dir = "across" if rng.random() < 0.6 else "down"
    if first_dir == "across":
        r0 = size // 2
        c0 = max(0, (size - len(first.word)) // 2)
    else:
        r0 = max(0, (size - len(first.word)) // 2)
        c0 = size // 2

    _place_word(board, first.word, r0, c0, first_dir)
    placed.append((first, r0, c0, first_dir))
    used_words.add(first.word)

    # Múltiplas passadas para encaixar palavras cruzando o máximo possível
    for _pass in range(3):
        if len(placed) >= target_words:
            break
        progress = False
        for entry in ordered_candidates:
            if len(placed) >= target_words:
                break
            if entry.word in used_words:
                continue

            # Encontra melhores posições de interseção
            best_opts: list[tuple[float, int, int, str]] = []
            across_count = sum(1 for _, _, _, d in placed if d == "across")
            down_count = len(placed) - across_count

            for r in range(size):
                for c in range(size):
                    cell_ch = board[r][c]
                    if cell_ch is None:
                        continue
                    for idx, ch in enumerate(entry.word):
                        if ch != cell_ch:
                            continue
                        for direction in ("across", "down"):
                            sr = r if direction == "across" else r - idx
                            sc = c - idx if direction == "across" else c
                            inter = _can_place(board, size, entry.word, sr, sc, direction, True)
                            if inter > 0:
                                # Favorece múltiplas interseções e equilíbrio entre H e V
                                balance = 1.5 if (
                                    (direction == "across" and across_count <= down_count)
                                    or (direction == "down" and down_count <= across_count)
                                ) else 0.0
                                center_dist = abs(sr - size / 2) + abs(sc - size / 2)
                                sc_val = inter * 10.0 + balance - center_dist * 0.25 + rng.random() * 0.5
                                best_opts.append((sc_val, sr, sc, direction))

            if best_opts:
                best_opts.sort(key=lambda x: x[0], reverse=True)
                _, br, bc, bdir = best_opts[0]
                _place_word(board, entry.word, br, bc, bdir)
                placed.append((entry, br, bc, bdir))
                used_words.add(entry.word)
                progress = True
        if not progress:
            break

    if len(placed) < max(6, target_words - 3):
        return None
    return _crop_board(board, placed)


def _assemble_puzzle(
    grid: list[list[str | None]],
    placed: list[tuple[LexiconEntry, int, int, str]],
    profile: DifficultyProfile,
    rng: random.Random,
) -> dict[str, Any]:
    rows = len(grid)
    cols = len(grid[0])

    # Mapeia posições iniciais para numeração padrão (cima->baixo, esquerda->direita)
    by_start: dict[tuple[int, int, str], LexiconEntry] = {
        (r, c, d): e for e, r, c, d in placed
    }

    numbers: list[list[int]] = [[0] * cols for _ in range(rows)]
    across: list[dict[str, Any]] = []
    down: list[dict[str, Any]] = []
    next_num = 1

    for r in range(rows):
        for c in range(cols):
            if grid[r][c] is None:
                continue
            has_across = (r, c, "across") in by_start
            has_down = (r, c, "down") in by_start
            if not (has_across or has_down):
                continue
            num = next_num
            next_num += 1
            numbers[r][c] = num

            if has_across:
                e = by_start[(r, c, "across")]
                clue_text, clue_style = _pick_clue(e, profile.crossword_clue_weights, rng)
                across.append(
                    {
                        "number": num,
                        "row": r,
                        "col": c,
                        "length": len(e.word),
                        "answer": e.word,
                        "display": e.display,
                        "rarity": e.rarity,
                        "clue": clue_text,
                        "clue_style": clue_style,
                    }
                )
            if has_down:
                e = by_start[(r, c, "down")]
                clue_text, clue_style = _pick_clue(e, profile.crossword_clue_weights, rng)
                down.append(
                    {
                        "number": num,
                        "row": r,
                        "col": c,
                        "length": len(e.word),
                        "answer": e.word,
                        "display": e.display,
                        "rarity": e.rarity,
                        "clue": clue_text,
                        "clue_style": clue_style,
                    }
                )

    all_entries = across + down
    avg_len = round(sum(x["length"] for x in all_entries) / len(all_entries), 2)
    avg_rarity = round(sum(x["rarity"] for x in all_entries) / len(all_entries), 2)
    indirect_ratio = round(
        sum(1 for x in all_entries if x["clue_style"] == "indireta") / len(all_entries),
        2,
    )

    grid_rows = ["".join(ch if ch is not None else "#" for ch in row) for row in grid]

    return {
        "hash": crossword_hash(grid),
        "rows": rows,
        "cols": cols,
        "grid": grid_rows,  # '#' = bloco preto, 'A'-'Z' = solução sem acento
        "numbers": numbers,
        "across": across,
        "down": down,
        "stats": {
            "word_count": len(all_entries),
            "across_count": len(across),
            "down_count": len(down),
            "avg_word_length": avg_len,
            "avg_rarity": avg_rarity,
            "indirect_clue_ratio": indirect_ratio,
        },
    }


def validate_crossword(puzzle: dict[str, Any]) -> tuple[bool, list[str]]:
    """Valida todas as invariantes estruturais e lexicais de uma grade de palavras cruzadas."""
    errors: list[str] = []
    grid_rows: list[str] = puzzle.get("grid", [])
    rows = puzzle.get("rows", 0)
    cols = puzzle.get("cols", 0)

    if not grid_rows or len(grid_rows) != rows or any(len(r) != cols for r in grid_rows):
        return False, ["Dimensões da grade inválidas."]

    # 1. Caracteres permitidos apenas '#' e A-Z sem acento
    white_cells: list[tuple[int, int]] = []
    for r in range(rows):
        for c in range(cols):
            ch = grid_rows[r][c]
            if ch == "#":
                continue
            if not ("A" <= ch <= "Z"):
                errors.append(f"Caractere inválido '{ch}' em ({r},{c}).")
            else:
                white_cells.append((r, c))

    if not white_cells:
        return False, ["Grade sem células jogáveis."]

    # 2. Conectividade única (BFS)
    visited = {white_cells[0]}
    q = deque([white_cells[0]])
    while q:
        cr, cc = q.popleft()
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = cr + dr, cc + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid_rows[nr][nc] != "#" and (nr, nc) not in visited:
                visited.add((nr, nc))
                q.append((nr, nc))
    if len(visited) != len(white_cells):
        errors.append("Grade desconectada: há blocos brancos isolados.")

    # 3. Todas as sequências horizontais e verticais >= 2 devem corresponder exatamente às entradas
    across_map = {(e["row"], e["col"]): e for e in puzzle.get("across", [])}
    down_map = {(e["row"], e["col"]): e for e in puzzle.get("down", [])}

    # Checa horizontais na grade
    found_across: set[tuple[int, int]] = set()
    for r in range(rows):
        c = 0
        while c < cols:
            if grid_rows[r][c] == "#":
                c += 1
                continue
            start = c
            while c < cols and grid_rows[r][c] != "#":
                c += 1
            if c - start >= 2:
                found_across.add((r, start))
                word = grid_rows[r][start:c]
                entry = across_map.get((r, start))
                if entry is None:
                    errors.append(f"Sequência horizontal não declarada '{word}' em ({r},{start}).")
                elif entry["answer"] != word or entry["length"] != len(word):
                    errors.append(f"Inconsistência horizontal em ({r},{start}): '{word}' vs '{entry['answer']}'.")

    if found_across != set(across_map.keys()):
        errors.append("Conjunto de entradas horizontais difere das sequências da grade.")

    # Checa verticais na grade
    found_down: set[tuple[int, int]] = set()
    for c in range(cols):
        r = 0
        while r < rows:
            if grid_rows[r][c] == "#":
                r += 1
                continue
            start = r
            while r < rows and grid_rows[r][c] != "#":
                r += 1
            if r - start >= 2:
                found_down.add((start, c))
                word = "".join(grid_rows[k][c] for k in range(start, r))
                entry = down_map.get((start, c))
                if entry is None:
                    errors.append(f"Sequência vertical não declarada '{word}' em ({start},{c}).")
                elif entry["answer"] != word or entry["length"] != len(word):
                    errors.append(f"Inconsistência vertical em ({start},{c}): '{word}' vs '{entry['answer']}'.")

    if found_down != set(down_map.keys()):
        errors.append("Conjunto de entradas verticais difere das sequências da grade.")

    # 4. Sem palavras duplicadas, dicas não-vazias e palavras no léxico
    lex_words = {e.word for e in LEXICON}
    seen_answers: set[str] = set()
    for entry in puzzle.get("across", []) + puzzle.get("down", []):
        ans = entry["answer"]
        if ans in seen_answers:
            errors.append(f"Palavra duplicada: {ans}")
        seen_answers.add(ans)
        if ans not in lex_words:
            errors.append(f"Palavra fora do léxico PT-BR: {ans}")
        if not entry.get("clue") or len(entry["clue"].strip()) < 5:
            errors.append(f"Dica inválida para {ans}")

    return len(errors) == 0, errors


def generate_crossword(
    profile: DifficultyProfile,
    seed: int,
    used_hashes: set[str] | None = None,
    max_attempts: int = 90,
) -> dict[str, Any]:
    """Gera uma grade de Palavras Cruzadas PT-BR validada, inédita e calibrada para a semana."""
    rng = random.Random(seed)
    used = used_hashes if used_hashes is not None else set()

    best_score = -1e9
    best_puzzle: dict[str, Any] | None = None

    for _ in range(max_attempts):
        attempt = _build_single_attempt(profile, rng, LEXICON)
        if attempt is None:
            continue
        grid, placed = attempt
        h = crossword_hash(grid)
        if h in used:
            continue

        puzzle = _assemble_puzzle(grid, placed, profile, rng)
        ok, _errs = validate_crossword(puzzle)
        if not ok:
            continue

        stats = puzzle["stats"]
        # Avalia aderência ao perfil da semana
        word_score = stats["word_count"] * 4.0
        balance_penalty = abs(stats["across_count"] - stats["down_count"]) * 2.5
        len_penalty = abs(stats["avg_word_length"] - profile.crossword_target_avg_len) * 8.0
        target_rarity = (
            1.0 * profile.crossword_rarity_weights[0]
            + 2.0 * profile.crossword_rarity_weights[1]
            + 3.0 * profile.crossword_rarity_weights[2]
        )
        rarity_penalty = abs(stats["avg_rarity"] - target_rarity) * 18.0

        # Densidade de interseções
        total_letters = sum(len(e.word) for e, _, _, _ in placed)
        white_count = sum(1 for row in puzzle["grid"] for ch in row if ch != "#")
        intersections = total_letters - white_count
        inter_score = intersections * 2.5

        score = word_score + inter_score - balance_penalty - len_penalty - rarity_penalty
        if score > best_score:
            best_score = score
            best_puzzle = puzzle

    if best_puzzle is None:
        raise RuntimeError("Não foi possível gerar Palavras Cruzadas válidas e inéditas.")
    return best_puzzle
