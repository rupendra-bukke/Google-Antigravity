"""Failure alerts: one short message when something the app relies on is missing.

Off until set up. To turn it on, add two settings on the Render prod service:
- TELEGRAM_BOT_TOKEN: the token Telegram's @BotFather gives for your bot.
- TELEGRAM_CHAT_ID: your chat id with that bot.
(Add the same two as GitHub Actions secrets to get a message when a
scheduled workflow fails.)

What it checks: at 15:42 IST on NSE trading days, after the close jobs, the
prod server looks for today's 7 checkpoint slots and 2 AI snapshots for
NIFTY 50, BANK NIFTY and SENSEX, and sends one message listing anything missing.
The dev server does not send alerts unless ALERTS_ON_DEV=on.

The last result is shown on /health under "daily_check" either way.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

import httpx

from config import settings

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

_last_daily_check: dict | None = None


def alerts_configured() -> bool:
    return bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip() and os.getenv("TELEGRAM_CHAT_ID", "").strip())


def alerts_allowed_here() -> bool:
    if not settings.is_dev:
        return True
    return os.getenv("ALERTS_ON_DEV", "").strip().lower() in {"on", "true", "1", "yes"}


def last_daily_check() -> dict | None:
    return _last_daily_check


async def send_alert(text: str) -> dict:
    """Send one Telegram message. Never raises; returns what happened."""
    if not alerts_configured():
        return {"sent": False, "reason": "not_configured"}
    if not alerts_allowed_here():
        return {"sent": False, "reason": "dev_server"}

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    label = "Trade-Craft" if not settings.is_dev else "Trade-Craft DEV"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": f"{label}: {text}"[:4000], "disable_web_page_preview": True},
            )
        if resp.status_code == 200:
            return {"sent": True}
        # Never log the URL: it holds the bot token.
        logger.warning("[ALERTS] Telegram returned HTTP %s", resp.status_code)
        return {"sent": False, "reason": f"telegram_http_{resp.status_code}"}
    except Exception as exc:
        logger.warning("[ALERTS] Telegram send failed: %s", type(exc).__name__)
        return {"sent": False, "reason": type(exc).__name__}


async def find_missing_today(date_str: str) -> list[str]:
    """Checkpoint slots and AI snapshots that should exist for today but don't."""
    # Imported here to avoid import cycles (routers import services).
    from routers.analyze import AI_DECISION_SYMBOLS, AI_SNAPSHOT_WINDOWS, _load_scheduled_ai_snapshot
    from services.checkpoint_store import CHECKPOINTS, load_checkpoint

    names = {"^NSEI": "NIFTY", "^NSEBANK": "BANKNIFTY", "^BSESN": "SENSEX"}
    missing: list[str] = []

    for cp in CHECKPOINTS:
        absent = []
        for sym in AI_DECISION_SYMBOLS:
            if await load_checkpoint(date_str, cp["id"], sym) is None:
                absent.append(names.get(sym, sym))
        if absent:
            missing.append(f"checkpoint {cp['time']} ({', '.join(absent)})")

    for slot in AI_SNAPSHOT_WINDOWS:
        absent = [names.get(sym, sym) for sym in AI_DECISION_SYMBOLS if _load_scheduled_ai_snapshot(date_str, sym, slot["id"]) is None]
        if absent:
            missing.append(f"AI snapshot {slot['time']} ({', '.join(absent)})")

    return missing


async def run_daily_check(now: datetime | None = None) -> dict:
    """End-of-day check; sends one alert if anything is missing."""
    global _last_daily_check
    now_ist = (now or datetime.now(timezone.utc)).astimezone(IST)
    date_str = now_ist.strftime("%Y-%m-%d")

    try:
        missing = await find_missing_today(date_str)
    except Exception as exc:
        missing = [f"daily check could not run ({type(exc).__name__})"]

    result: dict = {
        "date": date_str,
        "checked_at": now_ist.isoformat(timespec="seconds"),
        "status": "ok" if not missing else "missing",
        "missing": missing,
    }
    if missing:
        result["alert"] = await send_alert(f"{date_str} missing: " + "; ".join(missing))
    _last_daily_check = result
    return result
