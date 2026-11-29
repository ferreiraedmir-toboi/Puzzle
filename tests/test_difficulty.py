"""Testes unitários do cálculo de dificuldade progressiva (+5% por semana)."""

from __future__ import annotations

from datetime import date
import unittest

from generator.difficulty import compute_difficulty, compute_week


class TestDifficulty(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = {
            "start_date": "2026-11-29",
            "difficulty": {
                "weekly_growth_rate": 0.05,
                "max_week_cap": 26,
                "max_level": 10,
                "sudoku_base_clues": 40,
                "sudoku_clue_decay": 0.95,
                "sudoku_min_clues": 24,
            },
        }

    def test_week_formula(self) -> None:
        start = date(2026, 11, 29)
        self.assertEqual(compute_week(date(2026, 11, 29), start), 1)
        self.assertEqual(compute_week(date(2026, 12, 5), start), 1)
        self.assertEqual(compute_week(date(2026, 12, 6), start), 2)
        # Antes do início permanece Semana 1
        self.assertEqual(compute_week(date(2026, 11, 1), start), 1)

    def test_week_1_and_week_10_progression(self) -> None:
        w1 = compute_difficulty(config=self.cfg, week_override=1)
        w10 = compute_difficulty(config=self.cfg, week_override=10)
        w26 = compute_difficulty(config=self.cfg, week_override=26)
        w40 = compute_difficulty(config=self.cfg, week_override=40)

        self.assertEqual(w1.factor, 1.0)
        self.assertEqual(w1.level, 1)
        self.assertEqual(w1.sudoku_clues, 40)
        self.assertEqual(w1.crossword_grid_size, 7)

        # Semana 10: 1.05^9 ≈ 1.5513, pistas = round(40 * 0.95^9) = 25
        self.assertAlmostEqual(w10.factor, round(1.05**9, 4), places=4)
        self.assertEqual(w10.sudoku_clues, 25)
        self.assertEqual(w10.sudoku_min_technique, "naked_pair")
        self.assertEqual(w10.crossword_grid_size, 9)
        self.assertGreater(w10.level, w1.level)
        self.assertGreater(w10.crossword_target_avg_len, w1.crossword_target_avg_len)
        self.assertGreater(w10.crossword_clue_weights[2], w1.crossword_clue_weights[2])

        # Teto máximo (Semana 26 e além)
        self.assertEqual(w26.level, 10)
        self.assertEqual(w26.sudoku_clues, 24)
        self.assertEqual(w26.sudoku_min_technique, "x_wing")
        self.assertEqual(w26.crossword_grid_size, 11)
        self.assertTrue(w40.capped)
        self.assertEqual(w40.effective_week, 26)
        self.assertEqual(w40.factor, w26.factor)
        self.assertEqual(w40.level, 10)
        self.assertEqual(w40.sudoku_clues, 24)


if __name__ == "__main__":
    unittest.main()
