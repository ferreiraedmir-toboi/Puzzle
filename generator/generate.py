"""CLI principal de geração diária dos puzzles (Sudoku + Palavras Cruzadas PT-BR).

Uso:
  python3 -m generator.generate                        # gera próximos 7 dias + atualiza index.json
  python3 -m generator.generate --semana 10            # simula a Semana 10 (imprime resumo)
  python3 -m generator.generate --semana 10 --output data/examples/semana-10.json
  python3 -m generator.generate --date 2026-12-01 --days-ahead 7
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any
from zoneinfo import ZoneInfo

from .crossword import generate_crossword, validate_crossword
from .difficulty import compute_difficulty, load_config
from .sudoku import count_solutions, flatten, generate_sudoku, is_valid_solution

BRT = ZoneInfo("America/Sao_Paulo")


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _seed_for(date_str: str, week_override: int | None = None, salt: str = "") -> int:
    key = f"puzzle-diario:{date_str}:w={week_override}:{salt}"
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:12], 16)


def generate_day_bundle(
    target_date: date,
    config: dict[str, Any],
    used_sudoku_hashes: set[str],
    used_crossword_hashes: set[str],
    week_override: int | None = None,
) -> dict[str, Any]:
    """Gera e valida o pacote completo de um dia (Sudoku + Cruzadas)."""
    profile = compute_difficulty(target_date=target_date, config=config, week_override=week_override)
    date_str = target_date.isoformat()

    sudoku = generate_sudoku(
        profile=profile,
        seed=_seed_for(date_str, week_override, "sudoku"),
        used_hashes=used_sudoku_hashes,
    )
    # Verificação final de segurança antes de gravar
    if count_solutions(flatten(sudoku["grid"]), limit=2) != 1:
        raise RuntimeError(f"Validação falhou: Sudoku de {date_str} não tem solução única.")
    if not is_valid_solution(flatten(sudoku["solution"])):
        raise RuntimeError(f"Validação falhou: solução do Sudoku de {date_str} inválida.")

    crossword = generate_crossword(
        profile=profile,
        seed=_seed_for(date_str, week_override, "crossword"),
        used_hashes=used_crossword_hashes,
    )
    ok_cw, errs_cw = validate_crossword(crossword)
    if not ok_cw:
        raise RuntimeError(f"Validação falhou nas Cruzadas de {date_str}: {errs_cw}")

    now_brt = datetime.now(BRT).isoformat(timespec="seconds")
    return {
        "schema_version": 1,
        "date": date_str,
        "generated_at": now_brt,
        "simulated_week": week_override is not None,
        "difficulty": profile.to_dict(),
        "sudoku": sudoku,
        "crossword": crossword,
    }


def _date_summary(bundle: dict[str, Any]) -> dict[str, Any]:
    diff = bundle["difficulty"]
    cw_stats = bundle["crossword"]["stats"]
    return {
        "date": bundle["date"],
        "file": f"data/{bundle['date']}.json",
        "week": diff["week"],
        "level": diff["level"],
        "label": diff["label"],
        "factor": diff["factor"],
        "sudoku_clues": bundle["sudoku"]["clues"],
        "sudoku_technique": bundle["sudoku"]["max_technique_label"],
        "crossword_size": f"{bundle['crossword']['rows']}x{bundle['crossword']['cols']}",
        "crossword_words": cw_stats["word_count"],
        "sudoku_hash": bundle["sudoku"]["hash"],
        "crossword_hash": bundle["crossword"]["hash"],
    }


def run_daily_generation(
    data_dir: Path,
    base_date: date,
    days_ahead: int | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Gera a janela de próximos dias e atualiza /data/index.json preservando histórico de 14 dias."""
    config = load_config(data_dir / "config.json")
    ahead = days_ahead if days_ahead is not None else int(config.get("days_ahead", 7))
    history_days = int(config.get("history_days", 14))

    hashes_path = data_dir / "history_hashes.json"
    hashes_data = _load_json(hashes_path, {"sudoku": [], "crossword": []})
    used_sudoku: set[str] = set(hashes_data.get("sudoku", []))
    used_crossword: set[str] = set(hashes_data.get("crossword", []))

    generated_dates: list[str] = []
    skipped_dates: list[str] = []

    for offset in range(ahead):
        d = base_date + timedelta(days=offset)
        d_str = d.isoformat()
        target_file = data_dir / f"{d_str}.json"

        if target_file.exists() and not force:
            skipped_dates.append(d_str)
            continue

        bundle = generate_day_bundle(
            target_date=d,
            config=config,
            used_sudoku_hashes=used_sudoku,
            used_crossword_hashes=used_crossword,
        )
        _atomic_write_json(target_file, bundle)
        used_sudoku.add(bundle["sudoku"]["hash"])
        used_crossword.add(bundle["crossword"]["hash"])
        generated_dates.append(d_str)

    # Atualiza catálogo de hashes
    _atomic_write_json(
        hashes_path,
        {
            "updated_at": datetime.now(BRT).isoformat(timespec="seconds"),
            "sudoku": sorted(used_sudoku),
            "crossword": sorted(used_crossword),
        },
    )

    # Monta index.json com próximos 7 dias + histórico de 14 dias disponíveis
    upcoming: list[dict[str, Any]] = []
    for offset in range(ahead):
        d_str = (base_date + timedelta(days=offset)).isoformat()
        p = data_dir / f"{d_str}.json"
        if p.exists():
            upcoming.append(_date_summary(_load_json(p, {})))

    history: list[dict[str, Any]] = []
    for offset in range(1, history_days + 1):
        d_str = (base_date - timedelta(days=offset)).isoformat()
        p = data_dir / f"{d_str}.json"
        if p.exists():
            history.append(_date_summary(_load_json(p, {})))

    # Opcional: injeta VAPID public key a partir de env se estiver definido no CI
    push_cfg = dict(config.get("push", {}))
    env_vapid = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    if env_vapid:
        push_cfg["vapid_public_key"] = env_vapid
    env_app_url = os.environ.get("APP_URL", "").strip()
    if env_app_url:
        push_cfg["app_url"] = env_app_url

    index_payload = {
        "schema_version": 1,
        "generated_at": datetime.now(BRT).isoformat(timespec="seconds"),
        "timezone": config.get("timezone", "America/Sao_Paulo"),
        "today": base_date.isoformat(),
        "start_date": config.get("start_date"),
        "notify_time_brt": config.get("notify_time_brt", "06:30"),
        "days_ahead": ahead,
        "history_days": history_days,
        "push": push_cfg,
        "upcoming": upcoming,
        "history": history,
    }
    _atomic_write_json(data_dir / "index.json", index_payload)

    return {
        "base_date": base_date.isoformat(),
        "generated": generated_dates,
        "skipped": skipped_dates,
        "upcoming_count": len(upcoming),
        "history_count": len(history),
    }


def _print_bundle_summary(bundle: dict[str, Any]) -> None:
    diff = bundle["difficulty"]
    s = bundle["sudoku"]
    cw = bundle["crossword"]
    print(f"=== Puzzle Diário — {bundle['date']} ({diff['label']}) ===")
    print(
        f"Fator: {diff['factor']}x (Semana efetiva: {diff['effective_week']}"
        f"{', TETO' if diff['capped'] else ''})"
    )
    print(
        f"Sudoku: {s['clues']} pistas (alvo {s['target_clues']}) | "
        f"Técnica máx.: {s['max_technique_label']} | Técnicas: {', '.join(s['techniques'])} | "
        f"Hash: {s['hash']}"
    )
    print(
        f"Cruzadas PT-BR: grade {cw['rows']}x{cw['cols']} | {cw['stats']['word_count']} palavras "
        f"({cw['stats']['across_count']}H / {cw['stats']['down_count']}V) | "
        f"Comp. médio: {cw['stats']['avg_word_length']} | Raridade média: {cw['stats']['avg_rarity']} | "
        f"Dicas indiretas: {int(cw['stats']['indirect_clue_ratio'] * 100)}% | Hash: {cw['hash']}"
    )
    print("Amostra de dicas das Cruzadas:")
    for item in (cw["across"][:3] + cw["down"][:2]):
        print(f"  - [{item['clue_style']}] {item['display']} ({item['length']}): {item['clue']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gerador diário de Sudoku e Palavras Cruzadas PT-BR.")
    parser.add_argument("--date", type=str, default=None, help="Data base AAAA-MM-DD (padrão: hoje em BRT).")
    parser.add_argument("--days-ahead", type=int, default=None, help="Quantidade de dias futuros a garantir.")
    parser.add_argument("--semana", type=int, default=None, help="Simula geração para a semana N (ex.: --semana 10).")
    parser.add_argument("--output", type=str, default=None, help="Arquivo JSON de saída (usado com --semana).")
    parser.add_argument("--data-dir", type=str, default=None, help="Diretório /data do projeto.")
    parser.add_argument("--force", action="store_true", help="Regera arquivos já existentes.")
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parent.parent
    data_dir = Path(args.data_dir) if args.data_dir else root / "data"
    base_date = date.fromisoformat(args.date) if args.date else datetime.now(BRT).date()

    try:
        if args.semana is not None:
            config = load_config(data_dir / "config.json")
            sim_date = date.fromisoformat(config["start_date"]) + timedelta(days=(max(1, args.semana) - 1) * 7)
            bundle = generate_day_bundle(
                target_date=sim_date,
                config=config,
                used_sudoku_hashes=set(),
                used_crossword_hashes=set(),
                week_override=args.semana,
            )
            if args.output:
                _atomic_write_json(Path(args.output), bundle)
            _print_bundle_summary(bundle)
            return 0

        report = run_daily_generation(
            data_dir=data_dir,
            base_date=base_date,
            days_ahead=args.days_ahead,
            force=args.force,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(f"[ERRO] Geração falhou (último puzzle válido preservado): {exc}", file=sys.stderr)
        # Tenta alertar via fallback (Telegram/E-mail) sem quebrar o processo de log
        try:
            from .notify import send_error_alert

            send_error_alert(f"Falha na geração do Puzzle Diário ({base_date.isoformat()}): {exc}")
        except Exception as alert_exc:
            print(f"[AVISO] Não foi possível enviar alerta de erro: {alert_exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
