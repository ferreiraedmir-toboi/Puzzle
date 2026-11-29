"""Disparo diário às 06:30 BRT via Web Push (VAPID) com fallback Telegram Bot e E-mail (SMTP).

Variáveis de ambiente (GitHub Secrets):
  Web Push (principal):
    - VAPID_PUBLIC_KEY
    - VAPID_PRIVATE_KEY
    - VAPID_SUBJECT            (ex.: mailto:voce@exemplo.com)
    - PUSH_SUBSCRIPTIONS_JSON  (lista JSON ou objeto único de PushSubscription do Safari/iOS)
    - APP_URL                  (ex.: https://SEU_USUARIO.github.io/puzzle-diario/)

  Fallback Telegram Bot:
    - TELEGRAM_BOT_TOKEN
    - TELEGRAM_CHAT_ID

  Fallback E-mail (SMTP):
    - SMTP_HOST                (ex.: smtp.gmail.com)
    - SMTP_PORT                (padrão: 587)
    - SMTP_USER
    - SMTP_PASSWORD
    - ALERT_EMAIL_TO           (destinatário; padrão: SMTP_USER)
    - ALERT_EMAIL_FROM         (remetente; padrão: SMTP_USER)

Registra em /data/notify_log.json o horário real de envio em America/Sao_Paulo e o atraso
em relação às 06:30 BRT (útil para monitorar variações do cron do GitHub Actions).
"""

from __future__ import annotations

import argparse
from datetime import datetime
from email.message import EmailMessage
import json
import os
from pathlib import Path
import smtplib
import sys
from typing import Any
from urllib import error as urlerror
from urllib import request as urlrequest
from zoneinfo import ZoneInfo

BRT = ZoneInfo("America/Sao_Paulo")


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def parse_subscriptions(raw: str) -> list[dict[str, Any]]:
    raw = (raw or "").strip()
    if not raw:
        return []
    parsed = json.loads(raw)
    if isinstance(parsed, dict) and "endpoint" in parsed:
        return [parsed]
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict) and "endpoint" in item]
    return []


def send_web_push(
    subscriptions: list[dict[str, Any]],
    payload: dict[str, Any],
    vapid_private_key: str,
    vapid_subject: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "attempted": len(subscriptions),
        "sent": 0,
        "failed": 0,
        "errors": [],
    }
    if not subscriptions:
        result["errors"].append("Nenhuma assinatura Web Push configurada em PUSH_SUBSCRIPTIONS_JSON.")
        return result
    if not vapid_private_key:
        result["errors"].append("VAPID_PRIVATE_KEY não configurada.")
        return result

    if dry_run:
        result["sent"] = len(subscriptions)
        result["dry_run"] = True
        return result

    try:
        from pywebpush import WebPushException, webpush
    except ImportError as exc:
        result["failed"] = len(subscriptions)
        result["errors"].append(f"pywebpush não instalado: {exc}")
        return result

    data_json = json.dumps(payload, ensure_ascii=False)
    for idx, sub in enumerate(subscriptions):
        try:
            webpush(
                subscription_info=sub,
                data=data_json,
                vapid_private_key=vapid_private_key,
                vapid_claims={"sub": vapid_subject or "mailto:puzzle-diario@example.com"},
                ttl=43200,  # 12 horas
            )
            result["sent"] += 1
        except WebPushException as exc:
            result["failed"] += 1
            result["errors"].append(f"sub[{idx}]: {exc}")
        except Exception as exc:  # pragma: no cover - erro inesperado de rede
            result["failed"] += 1
            result["errors"].append(f"sub[{idx}]: {exc}")

    return result


def send_telegram(message: str, dry_run: bool = False) -> dict[str, Any]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return {"configured": False, "sent": False, "detail": "TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID ausentes."}
    if dry_run:
        return {"configured": True, "sent": True, "dry_run": True}

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = json.dumps(
        {
            "chat_id": chat_id,
            "text": message,
            "disable_web_page_preview": False,
        }
    ).encode("utf-8")
    req = urlrequest.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlrequest.urlopen(req, timeout=15) as resp:
            ok = 200 <= resp.status < 300
            return {"configured": True, "sent": ok, "status": resp.status}
    except urlerror.URLError as exc:
        return {"configured": True, "sent": False, "error": str(exc)}


def send_email(subject: str, body: str, dry_run: bool = False) -> dict[str, Any]:
    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587") or "587")
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip()
    to_addr = os.environ.get("ALERT_EMAIL_TO", "").strip() or user
    from_addr = os.environ.get("ALERT_EMAIL_FROM", "").strip() or user

    if not (host and user and password and to_addr):
        return {"configured": False, "sent": False, "detail": "Credenciais SMTP não configuradas."}
    if dry_run:
        return {"configured": True, "sent": True, "dry_run": True, "to": to_addr}

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg.set_content(body)

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=20) as smtp:
                smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as smtp:
                smtp.ehlo()
                smtp.starttls()
                smtp.login(user, password)
                smtp.send_message(msg)
        return {"configured": True, "sent": True, "to": to_addr}
    except Exception as exc:
        return {"configured": True, "sent": False, "error": str(exc)}


def send_error_alert(message: str) -> dict[str, Any]:
    """Envia alerta de falha de geração pelos canais de fallback disponíveis."""
    tg = send_telegram(f"⚠️ Puzzle Diário — Alerta\n{message}")
    em = send_email("⚠️ Puzzle Diário — Falha na geração", message)
    return {"telegram": tg, "email": em}


def _delay_from_target_minutes(now_brt: datetime, target_hhmm: str) -> float:
    try:
        hh, mm = [int(x) for x in target_hhmm.split(":")]
    except Exception:
        hh, mm = 6, 30
    scheduled = now_brt.replace(hour=hh, minute=mm, second=0, microsecond=0)
    return round((now_brt - scheduled).total_seconds() / 60.0, 1)


def run_daily_notify(
    data_dir: Path,
    date_override: str | None = None,
    always_fallback: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    now_brt = datetime.now(BRT)
    today_str = date_override or now_brt.date().isoformat()
    config = _load_json(data_dir / "config.json", {})
    puzzle_path = data_dir / f"{today_str}.json"
    puzzle = _load_json(puzzle_path, None)

    if puzzle is None:
        # Fallback para o último puzzle válido disponível no index.json
        index_data = _load_json(data_dir / "index.json", {})
        upcoming = index_data.get("upcoming", [])
        if upcoming:
            fallback_date = upcoming[0]["date"]
            puzzle = _load_json(data_dir / f"{fallback_date}.json", {})
            today_str = fallback_date
        else:
            puzzle = {"difficulty": {"week": 1, "level": 1, "label": "Semana 1 • Nível 1"}}

    diff = puzzle.get("difficulty", {})
    week = diff.get("week", 1)
    level = diff.get("level", 1)
    target_time = config.get("notify_time_brt", "06:30")

    app_url = (
        os.environ.get("APP_URL", "").strip()
        or config.get("push", {}).get("app_url", "").strip()
    )
    deep_link = f"{app_url.rstrip('/')}/?date={today_str}" if app_url else f"./?date={today_str}"

    push_body = f"🧩 Seus passatempos de hoje estão prontos (Semana {week})"
    push_payload = {
        "title": "Puzzle Diário",
        "body": push_body,
        "date": today_str,
        "week": week,
        "level": level,
        "url": f"./?date={today_str}",
        "tag": f"puzzle-diario-{today_str}",
        "sent_at_brt": now_brt.isoformat(timespec="seconds"),
    }

    subs = parse_subscriptions(os.environ.get("PUSH_SUBSCRIPTIONS_JSON", ""))
    vapid_private = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    vapid_subject = os.environ.get("VAPID_SUBJECT", "mailto:puzzle-diario@example.com").strip()

    push_res = send_web_push(
        subscriptions=subs,
        payload=push_payload,
        vapid_private_key=vapid_private,
        vapid_subject=vapid_subject,
        dry_run=dry_run,
    )

    need_fallback = always_fallback or push_res["sent"] == 0 or push_res["failed"] > 0
    telegram_res: dict[str, Any] = {"skipped": not need_fallback}
    email_res: dict[str, Any] = {"skipped": not need_fallback}

    if need_fallback:
        fallback_msg = (
            f"{push_body}\n"
            f"Nível {level} • Data: {today_str}\n"
            f"Jogar agora: {deep_link}\n"
            f"(Enviado às {now_brt.strftime('%H:%M')} BRT)"
        )
        telegram_res = send_telegram(fallback_msg, dry_run=dry_run)
        email_res = send_email(
            subject=f"🧩 Puzzle Diário pronto — Semana {week} ({today_str})",
            body=fallback_msg,
            dry_run=dry_run,
        )

    log_entry = {
        "date": today_str,
        "week": week,
        "level": level,
        "scheduled_brt": target_time,
        "actual_sent_brt": now_brt.isoformat(timespec="seconds"),
        "actual_time_hhmm": now_brt.strftime("%H:%M"),
        "cron_delay_minutes": _delay_from_target_minutes(now_brt, target_time),
        "web_push": push_res,
        "fallback_triggered": need_fallback,
        "telegram": telegram_res,
        "email": email_res,
        "dry_run": dry_run,
    }

    if not dry_run:
        log_path = data_dir / "notify_log.json"
        history = _load_json(log_path, [])
        if not isinstance(history, list):
            history = []
        history.append(log_entry)
        _atomic_write_json(log_path, history[-30:])

    return log_entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Envio de aviso diário às 06:30 BRT (Web Push + fallback).")
    parser.add_argument("--date", type=str, default=None, help="Data AAAA-MM-DD (padrão: hoje em BRT).")
    parser.add_argument("--data-dir", type=str, default=None, help="Diretório /data.")
    parser.add_argument("--always-fallback", action="store_true", help="Dispara Telegram/E-mail mesmo se Push funcionar.")
    parser.add_argument("--dry-run", action="store_true", help="Simula o envio sem chamar APIs externas.")
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parent.parent
    data_dir = Path(args.data_dir) if args.data_dir else root / "data"

    entry = run_daily_notify(
        data_dir=data_dir,
        date_override=args.date,
        always_fallback=args.always_fallback,
        dry_run=args.dry_run,
    )
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
