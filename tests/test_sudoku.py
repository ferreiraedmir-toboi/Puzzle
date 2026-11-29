"""Testes de unicidade, validade, deduplicação e técnicas do gerador de Sudoku."""

from __future__ import annotations

import unittest

from generator.difficulty import compute_difficulty
from generator.sudoku import (
    count_solutions,
    flatten,
    generate_sudoku,
    is_valid_solution,
    solve_sudoku,
)


class TestSudoku(unittest.TestCase):
    def test_unique_solution_across_weeks(self) -> None:
        used: set[str] = set()
        for week in (1, 10, 20):
            profile = compute_difficulty(week_override=week)
            p = generate_sudoku(profile=profile, seed=1000 + week, used_hashes=used, max_attempts=35)
            cells = flatten(p["grid"])
            sol = flatten(p["solution"])

            self.assertNotIn(p["hash"], used)
            used.add(p["hash"])
            self.assertTrue(is_valid_solution(sol))
            self.assertEqual(count_solutions(cells, limit=2), 1, f"Semana {week} não teve solução única")
            self.assertEqual(solve_sudoku(cells), sol)
            self.assertGreaterEqual(p["clues"], 24)
            # Confere que toda pista do grid bate com a solução
            for g_val, s_val in zip(cells, sol):
                if g_val != 0:
                    self.assertEqual(g_val, s_val)

    def test_non_unique_grid_detected(self) -> None:
        empty = [0] * 81
        self.assertEqual(count_solutions(empty, limit=2), 2)

    def test_never_repeats_hash(self) -> None:
        profile = compute_difficulty(week_override=1)
        p1 = generate_sudoku(profile=profile, seed=42, used_hashes=set(), max_attempts=15)
        p2 = generate_sudoku(profile=profile, seed=42, used_hashes={p1["hash"]}, max_attempts=15)
        self.assertNotEqual(p1["hash"], p2["hash"])


if __name__ == "__main__":
    unittest.main()
