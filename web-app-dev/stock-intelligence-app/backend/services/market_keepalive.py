"""Keep the free Render instance awake through NSE market hours.

Render's free plan puts a web service to sleep after about 15 minutes with no
incoming request. A sleeping server cannot run its own 10:00 / 14:30 / 15:35
jobs, and GitHub's scheduled wake-ups can start hours late. So once anything
wakes the server on a trading day, it calls its own public /health address
every 10 minutes until 15:45 IST. The call goes out to the internet and back in
through Render, so Render counts it as traffic and keeps the server up.

Settings (all optional):
- RENDER_EXTERNAL_URL: set by Render itself; the address the server calls.
- MARKET_KEEPALIVE_URL: use this address instead (for example a custom domain).
- MARKET_KEEPALIVE: "on" or "off". When not set, the self-ping is on for
  prod and off for the dev server (APP_ENV=development), so dev sleeps when
  nobody uses it and does not spend Render's free hours. Opening the dev app,
  or running a workflow by hand with target "dev", still wakes it.
"""

from __future__ import annotations

import os
from datetime import datetime, time, timedelta, timezone

import httpx

from config import settings
from services.market_data import is_nse_trading_day

IST = timezone(timedelta(hours=5, minutes=30))

# 08:30 so a morning wake-up before the 09:15 open is held; 15:45 so the
# 15:31 / 15:35 / 15:36 close jobs still run on an awake server.
KEEPALIVE_START_IST = time(8, 30)
KEEPALIVE_END_IST = time(15, 45)
KEEPALIVE_EVERY_MINUTES = 10


def keepalive_enabled() -> bool:
    raw = os.getenv("MARKET_KEEPALIVE", "").strip().lower()
    if raw in {"off", "false", "0", "no"}:
        return False
    if raw in {"on", "true", "1", "yes"}:
        return True
    return not settings.is_dev


def keepalive_base_url() -> str:
    url = os.getenv("MARKET_KEEPALIVE_URL", "").strip() or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    return url.rstrip("/")


def should_self_ping(now_ist: datetime) -> bool:
    """True on NSE trading days between 08:30 and 15:45 IST."""
    now_ist = now_ist.astimezone(IST)
    if not is_nse_trading_day(now_ist.date()):
        return False
    return KEEPALIVE_START_IST <= now_ist.time() < KEEPALIVE_END_IST


async def market_hours_self_ping(now: datetime | None = None) -> dict:
    """Call our own /health so Render does not put the server to sleep."""
    now_ist = (now or datetime.now(timezone.utc)).astimezone(IST)

    if not keepalive_enabled():
        return {"status": "skipped", "reason": "disabled"}
    if not should_self_ping(now_ist):
        return {"status": "skipped", "reason": "outside_market_hours"}

    base = keepalive_base_url()
    if not base:
        return {"status": "skipped", "reason": "no_public_url"}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(f"{base}/health", headers={"User-Agent": "trade-craft-keepalive"})
        return {"status": "ok" if resp.status_code < 500 else "error", "status_code": resp.status_code}
    except Exception as exc:  # network blip: the next run in 10 minutes tries again
        return {"status": "error", "detail": str(exc)[:200]}
