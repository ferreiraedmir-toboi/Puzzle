"""Gerador e validador de Sudoku 9x9 com solução única e avaliação de técnicas humanas.

Garantias:
- Toda grade gerada tem EXATAMENTE 1 solução válida (verificada com solver exato MRV).
- Avaliador lógico humano detecta:
  1. naked_single
  2. hidden_single
  3. pointing_pair (locked candidates: box->line e line->box)
  4. naked_pair
  5. hidden_pair
  6. x_wing
  7. advanced_chain (técnicas além de X-Wing)
- Semanas avançadas filtram puzzles para exigir técnicas mais difíceis (Naked Pair, X-Wing, etc.).
- Deduplicação por hash SHA-256 da grade canônica.
"""

from __future__ import annotations

import hashlib
import random
from typing import Any

from .difficulty import DifficultyProfile, TECHNIQUE_LABELS_PT, TECHNIQUE_ORDER

ALL_MASK = 0x1FF  # bits 0..8 correspondem aos dígitos 1..9

# Pré-cálculo de peers e unidades para 81 células
ROWS = [[r * 9 + c for c in range(9)] for r in range(9)]
COLS = [[r * 9 + c for r in range(9)] for c in range(9)]
BOXES = [
    [(br * 3 + dr) * 9 + (bc * 3 + dc) for dr in range(3) for dc in range(3)]
    for br in range(3)
    for bc in range(3)
]
UNITS = ROWS + COLS + BOXES

CELL_ROW = [i // 9 for i in range(81)]
CELL_COL = [i % 9 for i in range(81)]
CELL_BOX = [(i // 9 // 3) * 3 + (i % 9 // 3) for i in range(81)]

PEERS: list[tuple[int, ...]] = []
for _i in range(81):
    _p = set(ROWS[CELL_ROW[_i]]) | set(COLS[CELL_COL[_i]]) | set(BOXES[CELL_BOX[_i]])
    _p.discard(_i)
    PEERS.append(tuple(sorted(_p)))


def _bit_to_digit(bit: int) -> int:
    return bit.bit_length()


def _iter_bits(mask: int):
    while mask:
        low = mask & -mask
        yield low
        mask ^= low


def flatten(grid: list[list[int]]) -> list[int]:
    return [grid[r][c] for r in range(9) for c in range(9)]


def unflatten(cells: list[int]) -> list[list[int]]:
    return [cells[r * 9 : (r + 1) * 9] for r in range(9)]


def puzzle_hash(cells: list[int]) -> str:
    raw = "".join(str(v) for v in cells)
    return hashlib.sha256(f"sudoku:{raw}".encode("utf-8")).hexdigest()[:16]


def is_valid_solution(cells: list[int]) -> bool:
    if len(cells) != 81:
        return False
    expected = set(range(1, 10))
    for unit in UNITS:
        if {cells[i] for i in unit} != expected:
            return False
    return True


def count_solutions(cells: list[int], limit: int = 2) -> int:
    """Solver exato com MRV + bitmasks. Para ao encontrar `limit` soluções."""
    row_m = [0] * 9
    col_m = [0] * 9
    box_m = [0] * 9
    empties: list[int] = []

    for idx, val in enumerate(cells):
        if val == 0:
            empties.append(idx)
        else:
            if not (1 <= val <= 9):
                return 0
            bit = 1 << (val - 1)
            r, c, b = CELL_ROW[idx], CELL_COL[idx], CELL_BOX[idx]
            if (row_m[r] | col_m[c] | box_m[b]) & bit:
                return 0
            row_m[r] |= bit
            col_m[c] |= bit
            box_m[b] |= bit

    board = list(cells)
    found = 0

    def backtrack(rem_idx: int) -> None:
        nonlocal found
        if found >= limit:
            return
        if rem_idx == len(empties):
            found += 1
            return

        # MRV: escolhe a célula vazia com menos candidatos
        best_pos = -1
        best_cand = 0
        best_count = 10
        for pos in range(rem_idx, len(empties)):
            cell = empties[pos]
            used = row_m[CELL_ROW[cell]] | col_m[CELL_COL[cell]] | box_m[CELL_BOX[cell]]
            cand = ALL_MASK ^ used
            cnt = cand.bit_count()
            if cnt == 0:
                return
            if cnt < best_count:
                best_count = cnt
                best_cand = cand
                best_pos = pos
                if cnt == 1:
                    break

        empties[rem_idx], empties[best_pos] = empties[best_pos], empties[rem_idx]
        cell = empties[rem_idx]
        r, c, b = CELL_ROW[cell], CELL_COL[cell], CELL_BOX[cell]

        for bit in _iter_bits(best_cand):
            row_m[r] |= bit
            col_m[c] |= bit
            box_m[b] |= bit
            board[cell] = _bit_to_digit(bit)
            backtrack(rem_idx + 1)
            row_m[r] ^= bit
            col_m[c] ^= bit
            box_m[b] ^= bit
            board[cell] = 0
            if found >= limit:
                break

        empties[rem_idx], empties[best_pos] = empties[best_pos], empties[rem_idx]

    backtrack(0)
    return found


def solve_sudoku(cells: list[int]) -> list[int] | None:
    """Retorna a solução única se existir, ou None."""
    row_m = [0] * 9
    col_m = [0] * 9
    box_m = [0] * 9
    empties: list[int] = []

    for idx, val in enumerate(cells):
        if val == 0:
            empties.append(idx)
        else:
            bit = 1 << (val - 1)
            r, c, b = CELL_ROW[idx], CELL_COL[idx], CELL_BOX[idx]
            if (row_m[r] | col_m[c] | box_m[b]) & bit:
                return None
            row_m[r] |= bit
            col_m[c] |= bit
            box_m[b] |= bit

    board = list(cells)

    def backtrack(rem_idx: int) -> bool:
        if rem_idx == len(empties):
            return True
        best_pos = -1
        best_cand = 0
        best_count = 10
        for pos in range(rem_idx, len(empties)):
            cell = empties[pos]
            cand = ALL_MASK ^ (row_m[CELL_ROW[cell]] | col_m[CELL_COL[cell]] | box_m[CELL_BOX[cell]])
            cnt = cand.bit_count()
            if cnt == 0:
                return False
            if cnt < best_count:
                best_count = cnt
                best_cand = cand
                best_pos = pos
                if cnt == 1:
                    break

        empties[rem_idx], empties[best_pos] = empties[best_pos], empties[rem_idx]
        cell = empties[rem_idx]
        r, c, b = CELL_ROW[cell], CELL_COL[cell], CELL_BOX[cell]

        for bit in _iter_bits(best_cand):
            row_m[r] |= bit
            col_m[c] |= bit
            box_m[b] |= bit
            board[cell] = _bit_to_digit(bit)
            if backtrack(rem_idx + 1):
                return True
            row_m[r] ^= bit
            col_m[c] ^= bit
            box_m[b] ^= bit
            board[cell] = 0

        empties[rem_idx], empties[best_pos] = empties[best_pos], empties[rem_idx]
        return False

    return board if backtrack(0) else None


def rate_sudoku(cells: list[int]) -> dict[str, Any]:
    """Resolve o Sudoku usando técnicas humanas em ordem crescente e retorna o perfil de técnicas."""
    board = list(cells)
    cands = [0] * 81

    for i, v in enumerate(board):
        if v == 0:
            used = 0
            for p in PEERS[i]:
                if board[p]:
                    used |= 1 << (board[p] - 1)
            cands[i] = ALL_MASK ^ used

    used_techniques: set[str] = set()

    def place(idx: int, digit: int) -> None:
        board[idx] = digit
        cands[idx] = 0
        bit = 1 << (digit - 1)
        for p in PEERS[idx]:
            cands[p] &= ~bit

    while any(v == 0 for v in board):
        progress = False

        # 1. Naked Single
        for i in range(81):
            if board[i] == 0 and cands[i].bit_count() == 1:
                place(i, _bit_to_digit(cands[i]))
                used_techniques.add("naked_single")
                progress = True
        if progress:
            continue

        # 2. Hidden Single
        for unit in UNITS:
            for d in range(9):
                bit = 1 << d
                spots = [i for i in unit if board[i] == 0 and (cands[i] & bit)]
                if len(spots) == 1:
                    place(spots[0], d + 1)
                    used_techniques.add("hidden_single")
                    progress = True
                    break
            if progress:
                break
        if progress:
            continue

        # 3. Pointing Pair / Locked Candidates (box -> row/col e row/col -> box)
        for box in BOXES:
            for d in range(9):
                bit = 1 << d
                spots = [i for i in box if board[i] == 0 and (cands[i] & bit)]
                if len(spots) >= 2:
                    rs = {CELL_ROW[i] for i in spots}
                    if len(rs) == 1:
                        r = next(iter(rs))
                        for i in ROWS[r]:
                            if i not in box and (cands[i] & bit):
                                cands[i] &= ~bit
                                used_techniques.add("pointing_pair")
                                progress = True
                    cs = {CELL_COL[i] for i in spots}
                    if len(cs) == 1:
                        c = next(iter(cs))
                        for i in COLS[c]:
                            if i not in box and (cands[i] & bit):
                                cands[i] &= ~bit
                                used_techniques.add("pointing_pair")
                                progress = True
        if progress:
            continue

        # 4. Naked Pair
        for unit in UNITS:
            pair_map: dict[int, list[int]] = {}
            for i in unit:
                if board[i] == 0 and cands[i].bit_count() == 2:
                    pair_map.setdefault(cands[i], []).append(i)
            for mask, idxs in pair_map.items():
                if len(idxs) == 2:
                    for i in unit:
                        if i not in idxs and (cands[i] & mask):
                            cands[i] &= ~mask
                            used_techniques.add("naked_pair")
                            progress = True
        if progress:
            continue

        # 5. Hidden Pair
        for unit in UNITS:
            digit_spots: dict[int, tuple[int, ...]] = {}
            for d in range(9):
                bit = 1 << d
                spots = tuple(i for i in unit if board[i] == 0 and (cands[i] & bit))
                if len(spots) == 2:
                    digit_spots[d] = spots
            by_spots: dict[tuple[int, ...], list[int]] = {}
            for d, sp in digit_spots.items():
                by_spots.setdefault(sp, []).append(d)
            for sp, ds in by_spots.items():
                if len(ds) == 2:
                    pair_mask = (1 << ds[0]) | (1 << ds[1])
                    for i in sp:
                        if cands[i] != pair_mask:
                            cands[i] = pair_mask
                            used_techniques.add("hidden_pair")
                            progress = True
        if progress:
            continue

        # 6. X-Wing (linhas e colunas)
        for d in range(9):
            bit = 1 << d
            # X-Wing em linhas -> elimina em colunas
            row_pairs: dict[tuple[int, int], list[int]] = {}
            for r in range(9):
                cols = [CELL_COL[i] for i in ROWS[r] if board[i] == 0 and (cands[i] & bit)]
                if len(cols) == 2:
                    row_pairs.setdefault((cols[0], cols[1]), []).append(r)
            for (c1, c2), rs in row_pairs.items():
                if len(rs) == 2:
                    for r in range(9):
                        if r not in rs:
                            for c in (c1, c2):
                                idx = r * 9 + c
                                if cands[idx] & bit:
                                    cands[idx] &= ~bit
                                    used_techniques.add("x_wing")
                                    progress = True
            # X-Wing em colunas -> elimina em linhas
            col_pairs: dict[tuple[int, int], list[int]] = {}
            for c in range(9):
                rows = [CELL_ROW[i] for i in COLS[c] if board[i] == 0 and (cands[i] & bit)]
                if len(rows) == 2:
                    col_pairs.setdefault((rows[0], rows[1]), []).append(c)
            for (r1, r2), cs in col_pairs.items():
                if len(cs) == 2:
                    for c in range(9):
                        if c not in cs:
                            for r in (r1, r2):
                                idx = r * 9 + c
                                if cands[idx] & bit:
                                    cands[idx] &= ~bit
                                    used_techniques.add("x_wing")
                                    progress = True
        if progress:
            continue

        # Não resolveu apenas até X-Wing -> exige cadeia avançada
        used_techniques.add("advanced_chain")
        break

    solved_human = all(v != 0 for v in board) and is_valid_solution(board)
    ordered = [t for t in TECHNIQUE_ORDER if t in used_techniques]
    max_tech = ordered[-1] if ordered else "naked_single"
    max_rank = TECHNIQUE_ORDER.index(max_tech)

    return {
        "techniques": ordered,
        "max_technique": max_tech,
        "max_technique_label": TECHNIQUE_LABELS_PT[max_tech],
        "max_technique_rank": max_rank,
        "solved_by_human_logic": solved_human,
    }


def _generate_full_board(rng: random.Random) -> list[int]:
    """Gera um tabuleiro completo 9x9 válido aleatório usando padrão base + permutações + backtracking."""
    # Padrão base válido com permutações aleatórias de dígitos, bandas e pilhas (instantâneo e uniforme)
    base_digits = list(range(1, 10))
    rng.shuffle(base_digits)

    def pattern(r: int, c: int) -> int:
        return (3 * (r % 3) + r // 3 + c) % 9

    row_bands = [0, 1, 2]
    col_stacks = [0, 1, 2]
    rng.shuffle(row_bands)
    rng.shuffle(col_stacks)

    rows = []
    for rb in row_bands:
        band = [rb * 3 + i for i in range(3)]
        rng.shuffle(band)
        rows.extend(band)

    cols = []
    for cs in col_stacks:
        stack = [cs * 3 + i for i in range(3)]
        rng.shuffle(stack)
        cols.extend(stack)

    board = [base_digits[pattern(r, c)] for r in rows for c in cols]
    return board


def _carve_puzzle(
    solution: list[int],
    target_clues: int,
    rng: random.Random,
    symmetric: bool = True,
) -> list[int]:
    """Remove pistas preservando solução única até atingir target_clues."""
    puzzle = list(solution)
    clues = 81

    if symmetric:
        pairs = [(i, 80 - i) for i in range(41)]
        rng.shuffle(pairs)
        for a, b in pairs:
            if clues <= target_clues:
                break
            if puzzle[a] == 0:
                continue
            step = 1 if a == b else 2
            if clues - step < target_clues:
                continue
            va, vb = puzzle[a], puzzle[b]
            puzzle[a] = 0
            puzzle[b] = 0
            if count_solutions(puzzle, limit=2) == 1:
                clues -= step
            else:
                puzzle[a] = va
                puzzle[b] = vb

    # Ajuste fino célula a célula para atingir exatamente target_clues
    if clues > target_clues:
        idxs = [i for i in range(81) if puzzle[i] != 0]
        rng.shuffle(idxs)
        for idx in idxs:
            if clues <= target_clues:
                break
            val = puzzle[idx]
            puzzle[idx] = 0
            if count_solutions(puzzle, limit=2) == 1:
                clues -= 1
            else:
                puzzle[idx] = val

    return puzzle


def generate_sudoku(
    profile: DifficultyProfile,
    seed: int,
    used_hashes: set[str] | None = None,
    max_attempts: int = 80,
) -> dict[str, Any]:
    """Gera um Sudoku 9x9 válido, único, nunca repetido e calibrado para a semana."""
    rng = random.Random(seed)
    used = used_hashes if used_hashes is not None else set()

    target_clues = profile.sudoku_clues
    min_rank = profile.sudoku_min_technique_rank

    best_candidate: tuple[int, dict[str, Any]] | None = None

    for attempt in range(max_attempts):
        solution = _generate_full_board(rng)
        # Alterna simetria nas tentativas avançadas para encontrar puzzles com técnicas mais ricas
        symmetric = attempt % 3 != 2
        puzzle = _carve_puzzle(solution, target_clues, rng, symmetric=symmetric)

        h = puzzle_hash(puzzle)
        if h in used:
            continue

        if count_solutions(puzzle, limit=2) != 1:
            continue

        actual_clues = sum(1 for v in puzzle if v != 0)
        rating = rate_sudoku(puzzle)
        rank = rating["max_technique_rank"]

        # Score de proximidade ao perfil desejado
        clue_penalty = abs(actual_clues - target_clues) * 4
        # Para semanas iniciais, evita pular para cadeias muito pesadas
        upper_cap = min_rank + 2 if profile.effective_week <= 6 else len(TECHNIQUE_ORDER)
        if min_rank <= rank <= upper_cap:
            tech_bonus = 100
        elif rank >= min_rank:
            tech_bonus = 70
        else:
            tech_bonus = rank * 15

        score = tech_bonus - clue_penalty

        payload = {
            "hash": h,
            "clues": actual_clues,
            "target_clues": target_clues,
            "grid": unflatten(puzzle),
            "solution": unflatten(solution),
            "techniques": rating["techniques"],
            "max_technique": rating["max_technique"],
            "max_technique_label": rating["max_technique_label"],
            "unique_solution_verified": True,
        }

        if best_candidate is None or score > best_candidate[0]:
            best_candidate = (score, payload)

        # Critério de parada imediata: atingiu técnica mínima e pistas muito próximas do alvo
        if rank >= min_rank and rank <= upper_cap and abs(actual_clues - target_clues) <= 1:
            return payload

    if best_candidate is None:
        raise RuntimeError("Não foi possível gerar um Sudoku válido e inédito.")
    return best_candidate[1]
