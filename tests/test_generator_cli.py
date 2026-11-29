"""Testes de integração da CLI do gerador (janela 7+14 dias, --semana 10 e resiliência a falhas)."""

from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from generator.generate import main as generate_main
from generator.generate import run_daily_generation


class TestGeneratorCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="puzzle_diario_test_"))
        src_cfg = Path(__file__).resolve().parent.parent / "data" / "config.json"
        shutil.copy(src_cfg, self.tmpdir / "config.json")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_7_days_ahead_and_14_days_history_no_duplicates(self) -> None:
        # Gera 3 dias no passado e depois 7 dias a partir de hoje
        base = date(2026, 12, 10)
        run_daily_generation(self.tmpdir, base_date=base - timedelta(days=3), days_ahead=3)
        report = run_daily_generation(self.tmpdir, base_date=base, days_ahead=7)

        self.assertEqual(report["upcoming_count"], 7)
        self.assertEqual(report["history_count"], 3)

        index = json.loads((self.tmpdir / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(index["upcoming"]), 7)
        self.assertEqual(len(index["history"]), 3)

        all_items = index["upcoming"] + index["history"]
        sd_hashes = [x["sudoku_hash"] for x in all_items]
        cw_hashes = [x["crossword_hash"] for x in all_items]
        self.assertEqual(len(sd_hashes), len(set(sd_hashes)), "Hash de Sudoku repetido!")
        self.assertEqual(len(cw_hashes), len(set(cw_hashes)), "Hash de Cruzadas repetido!")

    def test_week_10_simulation_cli(self) -> None:
        out_file = self.tmpdir / "sim10.json"
        rc = generate_main(
            ["--semana", "10", "--data-dir", str(self.tmpdir), "--output", str(out_file)]
        )
        self.assertEqual(rc, 0)
        data = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertTrue(data["simulated_week"])
        self.assertEqual(data["difficulty"]["week"], 10)
        self.assertEqual(data["sudoku"]["clues"], 25)
        self.assertFalse((self.tmpdir / "index.json").exists())

    def test_failure_preserves_last_valid_puzzle(self) -> None:
        base = date(2026, 12, 1)
        run_daily_generation(self.tmpdir, base_date=base, days_ahead=2)
        valid_index_before = (self.tmpdir / "index.json").read_text(encoding="utf-8")

        with patch("generator.generate.generate_sudoku", side_effect=RuntimeError("Falha simulada")):
            rc = generate_main(["--date", "2026-12-03", "--days-ahead", "2", "--data-dir", str(self.tmpdir)])
            self.assertEqual(rc, 1)

        # index.json anterior continua íntegro e válido
        self.assertEqual((self.tmpdir / "index.json").read_text(encoding="utf-8"), valid_index_before)


if __name__ == "__main__":
    unittest.main()
