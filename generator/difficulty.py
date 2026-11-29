"""Cálculo de dificuldade progressiva (+5% por semana) para Sudoku e Palavras Cruzadas.

Fórmula oficial documentada:
- semana = floor((data_alvo - data_inicio) / 7) + 1  (mínimo 1)
- semana_efetiva = min(semana, max_week_cap)         (teto padrão: 26)
- fator = 1.05 ** (semana_efetiva - 1)               (cresce +5% por semana; teto ≈ 3.3864)
- nivel = 1..10 mapeado proporcionalmente ao fator entre semana 1 e semana_efetiva_max.

Sudoku:
- pistas = max(24, round(40 * (0.95 ** (semana_efetiva - 1))))
- técnica mínima exigida evolui com a semana:
  - Semanas 1–3: singles (Naked/Hidden Single)
  - Semanas 4–7: Pointing Pair ou Naked Pair
  - Semanas 8–12: Naked Pair ou superior (ex.: Semana 10)
  - Semanas 13+: X-Wing ou técnica avançada

Palavras Cruzadas (PT-BR):
- Combina 4 eixos em função do fator semanal:
  1. Tamanho da grade: 7x7 (sem 1–3) → 8x8 (4–6) → 9x9 (7–11) → 10x10 (12–17) → 11x11 (18+, teto)
  2. Comprimento médio alvo: 4.5 letras na sem 1 até 6.6 letras no teto
  3. Raridade lexical: mistura progressiva de palavras comuns (1), intermediárias (2) e cultas (3)
  4. Indireção das dicas: de diretas (85% na sem 1) até indiretas (75% no teto)
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date
import json
import math
from pathlib import Path
from typing import Any


TECHNIQUE_ORDER = [
    "naked_single",
    "hidden_single",
    "pointing_pair",
    "naked_pair",
    "hidden_pair",
    "x_wing",
    "advanced_chain",
]

TECHNIQUE_LABELS_PT = {
    "naked_single": "Único direto",
    "hidden_single": "Único oculto",
    "pointing_pair": "Par apontador",
    "naked_pair": "Par descoberto (Naked Pair)",
    "hidden_pair": "Par oculto (Hidden Pair)",
    "x_wing": "X-Wing",
    "advanced_chain": "Cadeia avançada",
}


@dataclass(frozen=True)
class DifficultyProfile:
    week: int
    effective_week: int
    capped: bool
    level: int
    max_level: int
    factor: float
    label: str
    # Sudoku
    sudoku_clues: int
    sudoku_min_technique: str
    sudoku_min_technique_rank: int
    # Cruzadas
    crossword_grid_size: int
    crossword_target_words: int
    crossword_target_avg_len: float
    crossword_rarity_weights: tuple[float, float, float]
    crossword_clue_weights: tuple[float, float, float]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["sudoku_min_technique_label"] = TECHNIQUE_LABELS_PT.get(
            self.sudoku_min_technique, self.sudoku_min_technique
        )
        return d


def load_config(config_path: Path | None = None) -> dict[str, Any]:
    if config_path is None:
        config_path = Path(__file__).resolve().parent.parent / "data" / "config.json"
    with config_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def compute_week(target_date: date, start_date: date) -> int:
    delta_days = (target_date - start_date).days
    return max(1, math.floor(delta_days / 7) + 1)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def compute_difficulty(
    target_date: date | None = None,
    config: dict[str, Any] | None = None,
    week_override: int | None = None,
) -> DifficultyProfile:
    cfg = config if config is not None else load_config()
    diff_cfg = cfg.get("difficulty", {})

    growth = float(diff_cfg.get("weekly_growth_rate", 0.05))
    max_week_cap = int(diff_cfg.get("max_week_cap", 26))
    max_level = int(diff_cfg.get("max_level", 10))
    base_clues = int(diff_cfg.get("sudoku_base_clues", 40))
    clue_decay = float(diff_cfg.get("sudoku_clue_decay", 0.95))
    min_clues = int(diff_cfg.get("sudoku_min_clues", 24))

    if week_override is not None:
        week = max(1, int(week_override))
    else:
        start_str = cfg.get("start_date", "2026-11-29")
        start_d = date.fromisoformat(start_str)
        ref_d = target_date if target_date is not None else start_d
        week = compute_week(ref_d, start_d)

    effective_week = min(week, max_week_cap)
    capped = week > max_week_cap

    factor = round((1.0 + growth) ** (effective_week - 1), 4)
    max_factor = (1.0 + growth) ** (max_week_cap - 1)
    progress = _clamp01((factor - 1.0) / (max_factor - 1.0)) if max_factor > 1.0 else 0.0

    level = min(max_level, max(1, 1 + round(progress * (max_level - 1))))

    # Sudoku: pistas = 40 * 0.95^(semana-1), piso 24
    sudoku_clues = max(min_clues, round(base_clues * (clue_decay ** (effective_week - 1))))

    if effective_week <= 3:
        min_tech = "hidden_single"
    elif effective_week <= 6:
        min_tech = "pointing_pair"
    elif effective_week <= 12:
        min_tech = "naked_pair"
    else:
        min_tech = "x_wing"

    min_tech_rank = TECHNIQUE_ORDER.index(min_tech)

    # Palavras Cruzadas: grade + comprimento médio + raridade + indireção
    if effective_week <= 3:
        cw_size = 7
        cw_words = 8
    elif effective_week <= 6:
        cw_size = 8
        cw_words = 10
    elif effective_week <= 11:
        cw_size = 9
        cw_words = 12
    elif effective_week <= 17:
        cw_size = 10
        cw_words = 14
    else:
        cw_size = 11
        cw_words = 16

    cw_avg_len = round(4.5 + progress * 2.1, 2)

    # Pesos de raridade (comum, intermediária, culta)
    r3 = round(min(0.55, max(0.0, (progress - 0.08) * 0.65)), 3)
    r2 = round(min(0.50, 0.15 + progress * 0.45 - max(0.0, progress - 0.55) * 0.30), 3)
    r1 = round(max(0.08, 1.0 - r2 - r3), 3)
    s_r = r1 + r2 + r3
    rarity_weights = (round(r1 / s_r, 3), round(r2 / s_r, 3), round(r3 / s_r, 3))

    # Pesos de indireção de dica (direta, média, indireta)
    c3 = round(min(0.75, max(0.0, (progress - 0.05) * 0.85)), 3)
    c2 = round(min(0.50, 0.15 + progress * 0.55 - max(0.0, progress - 0.50) * 0.55), 3)
    c1 = round(max(0.0, 1.0 - c2 - c3), 3)
    s_c = c1 + c2 + c3
    clue_weights = (round(c1 / s_c, 3), round(c2 / s_c, 3), round(c3 / s_c, 3))

    label = f"Semana {week} • Nível {level}"

    return DifficultyProfile(
        week=week,
        effective_week=effective_week,
        capped=capped,
        level=level,
        max_level=max_level,
        factor=factor,
        label=label,
        sudoku_clues=sudoku_clues,
        sudoku_min_technique=min_tech,
        sudoku_min_technique_rank=min_tech_rank,
        crossword_grid_size=cw_size,
        crossword_target_words=cw_words,
        crossword_target_avg_len=cw_avg_len,
        crossword_rarity_weights=rarity_weights,
        crossword_clue_weights=clue_weights,
    )
