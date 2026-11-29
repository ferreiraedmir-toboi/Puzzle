"""Testes de validade da grade, vocabulário PT-BR e deduplicação das Palavras Cruzadas."""

from __future__ import annotations

import unittest

from generator.crossword import generate_crossword, validate_crossword
from generator.difficulty import compute_difficulty


class TestCrossword(unittest.TestCase):
    def test_valid_crossword_across_weeks(self) -> None:
        used: set[str] = set()
        for week in (1, 10, 26):
            profile = compute_difficulty(week_override=week)
            cw = generate_crossword(profile=profile, seed=2000 + week, used_hashes=used, max_attempts=40)
            ok, errors = validate_crossword(cw)
            self.assertTrue(ok, f"Cruzadas Semana {week} inválidas: {errors}")
            self.assertNotIn(cw["hash"], used)
            used.add(cw["hash"])
            self.assertGreaterEqual(cw["stats"]["word_count"], 6)
            self.assertGreater(cw["stats"]["across_count"], 0)
            self.assertGreater(cw["stats"]["down_count"], 0)
            # Nenhuma letra acentuada na grade
            for row in cw["grid"]:
                for ch in row:
                    self.assertTrue(ch == "#" or ("A" <= ch <= "Z"))

    def test_validator_rejects_disconnected_grid(self) -> None:
        broken = {
            "rows": 3,
            "cols": 3,
            "grid": [
                "SOL",
                "###",
                "MAR",
            ],
            "across": [
                {"number": 1, "row": 0, "col": 0, "length": 3, "answer": "SOL", "clue": "Estrela do dia"},
                {"number": 2, "row": 2, "col": 0, "length": 3, "answer": "MAR", "clue": "Água salgada"},
            ],
            "down": [],
        }
        ok, errors = validate_crossword(broken)
        self.assertFalse(ok)
        self.assertTrue(any("desconectada" in e.lower() for e in errors))


if __name__ == "__main__":
    unittest.main()
