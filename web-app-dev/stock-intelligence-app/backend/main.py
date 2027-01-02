"""FastAPI application entry point with checkpoint scheduler."""

import hmac
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from routers.analyze import (
    ensure_latest_eod_snapshot_cache as ensure_latest_eod_cache_for_startup,
    ensure_missed_intraday_ai_snapshots,
    router as analyze_router,
    run_ai_snapshot_for_all_symbols,
    run_eod_ai_for_all_symbols,
)
from routers.checkpoints import (
    reconcile_missing_checkpoints,
    router as checkpoints_router,
    run_checkpoint_for_all_symbols,
)
from routers.learning_report import router as learning_report_router
from routers.finance import router as finance_router
from routers.tools_radar import router as tools_radar_router
from routers.stack_review import router as stack_review_router
from services.learning_report import generate_learning_report, start_week_report_on_startup
from services.tools_radar import run_tools_radar, start_from_cron as start_tools_radar_from_cron, start_on_startup as start_tools_radar_on_startup
from services.stack_review import (
    generate_stack_review,
    start_from_cron as start_stack_review_from_cron,
    start_on_startup as start_stack_review_on_startup,
)
from services.market_data import is_nse_trading_day
from services.keepalive import ping_supabase_auth, ping_upstash_redis
from services.alerts import alerts_allowed_here, alerts_configured, last_daily_check, run_daily_check, send_alert
from services.market_keepalive import (
    KEEPALIVE_EVERY_MINUTES,
    keepalive_base_url,
    keepalive_enabled,
    market_hours_self_ping,
)

IST = timezone(timedelta(hours=5, minutes=30))

# Render captures stdout through a pipe, which Python buffers, so print() lines from
# scheduled jobs showed up late or were lost when the server went to sleep.
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass
# Every CronTrigger must name the time zone itself. APScheduler 3 gives a bare
# CronTrigger(...) the server's local zone (UTC on Render), not the scheduler's,
# which ran the "14:30" snapshot at 20:00 IST and the 09:15 checkpoint at 14:45 IST.
SCHEDULER_TZ = "Asia/Kolkata"
scheduler = AsyncIOScheduler(timezone=SCHEDULER_TZ)

CHECKPOINT_SCHEDULE = [
    ("0915", 9, 15),
    ("0930", 9, 30),
    ("1000", 10, 0),
    ("1130", 11, 30),
    ("1300", 13, 0),
    ("1400", 14, 0),
    ("1500", 15, 0),
]

AI_SNAPSHOT_SCHEDULE = [
    ("1000", 10, 0),
    ("1430", 14, 30),
]

CAREER_PULSE_SCHEDULE = [
    ("0800", 8, 0),
]


async def _run_scheduled_checkpoint(checkpoint_id: str):
    """Run an intraday checkpoint only on actual NSE trading days."""
    today_ist = datetime.now(IST).date()
    if not is_nse_trading_day(today_ist):
        print(f"[CHECKPOINT] skipped {checkpoint_id} | non-trading day {today_ist}")
        return

    summary = await run_checkpoint_for_all_symbols(checkpoint_id)
    print(
        f"[CHECKPOINT] scheduler {checkpoint_id} | "
        f"saved={summary.get('saved_symbols')} failed={summary.get('failed_symbols')} "
        f"skipped={summary.get('skipped')}"
    )


for cp_id, hour, minute in CHECKPOINT_SCHEDULE:
    scheduler.add_job(
        _run_scheduled_checkpoint,
        CronTrigger(timezone=SCHEDULER_TZ, day_of_week="mon-fri", hour=hour, minute=minute),
        args=[cp_id],
        id=f"checkpoint_{cp_id}",
        replace_existing=True,
    )


async def _run_scheduled_ai_snapshot(snapshot_id: str):
    """Generate saved intraday AI snapshots only at planned times."""
    today_ist = datetime.now(IST).date()
    if not is_nse_trading_day(today_ist):
        print(f"[AI-SNAPSHOT] skipped {snapshot_id} | non-trading day {today_ist}")
        return

    from routers.analyze import ai_snapshot_window_status

    window = ai_snapshot_window_status(snapshot_id, datetime.now(IST))
    if window != "open":
        print(f"[AI-SNAPSHOT] skipped {snapshot_id} | {window}")
        return

    summary = await run_ai_snapshot_for_all_symbols(snapshot_id)
    print(
        f"[AI-SNAPSHOT] scheduler {snapshot_id} | "
        f"saved={summary.get('saved_symbols')} fallback={summary.get('fallback_symbols')}"
    )


for snapshot_id, hour, minute in AI_SNAPSHOT_SCHEDULE:
    scheduler.add_job(
        _run_scheduled_ai_snapshot,
        CronTrigger(timezone=SCHEDULER_TZ, day_of_week="mon-fri", hour=hour, minute=minute),
        args=[snapshot_id],
        id=f"ai_snapshot_{snapshot_id}",
        replace_existing=True,
        # If the event loop is busy (a Gemini call) right at the slot time, still
        # run the job a little late; the window check inside keeps it honest.
        misfire_grace_time=600,
        coalesce=True,
    )


async def _run_market_keepalive():
    """Stop Render's free plan from sleeping during market hours (see services/market_keepalive.py)."""
    result = await market_hours_self_ping()
    if result.get("status") != "skipped":
        print(f"[KEEPALIVE] self-ping {result}")


scheduler.add_job(
    _run_market_keepalive,
    CronTrigger(timezone=SCHEDULER_TZ, day_of_week="mon-fri", hour="8-15", minute=f"*/{KEEPALIVE_EVERY_MINUTES}"),
    id="market_keepalive",
    replace_existing=True,
    misfire_grace_time=120,
    coalesce=True,
)


async def _run_scheduled_career_pulse(job_id: str):
    """Data & AI Pulse: weekly learning strategy report.
    Runs daily but only calls Gemini when this week's report is missing."""
    summary = await generate_learning_report(trigger="scheduler")
    print(
        f"[LEARNING-REPORT] scheduler {job_id} | "
        f"status={summary.get('status')} week={summary.get('week')} reason={summary.get('reason', '')}"
    )


for job_id, hour, minute in CAREER_PULSE_SCHEDULE:
    scheduler.add_job(
        _run_scheduled_career_pulse,
        CronTrigger(timezone=SCHEDULER_TZ, hour=hour, minute=minute),
        args=[job_id],
        id=f"career_pulse_{job_id}",
        replace_existing=True,
    )


async def _run_scheduled_tools_radar():
    """Tools Radar: daily latest finds; weekly edition (Gemini) when this week's is missing."""
    summary = await run_tools_radar(trigger="scheduler")
    print(f"[TOOLS-RADAR] scheduler | status={summary.get('status')} week={summary.get('week')} reason={summary.get('reason', '')}")


scheduler.add_job(
    _run_scheduled_tools_radar,
    CronTrigger(timezone=SCHEDULER_TZ, hour=9, minute=10),
    id="tools_radar_daily",
    replace_existing=True,
    misfire_grace_time=3600,
    coalesce=True,
)


async def _run_scheduled_stack_review():
    """About this app: monthly stack review. Runs daily; only works when this month's review is missing."""
    summary = await generate_stack_review(trigger="scheduler")
    print(f"[STACK-REVIEW] scheduler | status={summary.get('status')} month={summary.get('month')} reason={summary.get('reason', '')}")


scheduler.add_job(
    _run_scheduled_stack_review,
    CronTrigger(timezone=SCHEDULER_TZ, hour=8, minute=25),
    id="stack_review_daily",
    replace_existing=True,
    misfire_grace_time=3600,
    coalesce=True,
)


async def _trigger_eod_analysis():
    """Run saved end-of-day next-day outlook at market close for dashboard symbols."""
    today_ist = datetime.now(IST).date()
    if not is_nse_trading_day(today_ist):
        print(f"[EOD] skipped | non-trading day {today_ist}")
        return

    try:
        summary = await run_eod_ai_for_all_symbols()
        print(
            f"[EOD] ok | date={summary.get('date')} saved={summary.get('saved_symbols')} "
            f"existing={summary.get('existing_symbols')} fallback={summary.get('fallback_symbols')}"
        )
    except Exception as exc:
        print(f"[EOD] failed: {exc}")


scheduler.add_job(
    _trigger_eod_analysis,
    CronTrigger(timezone=SCHEDULER_TZ, day_of_week="mon-fri", hour=15, minute=35),
    id="eod_analysis",
    replace_existing=True,
)


async def _run_eod_reconcile():
    """Backfill any missing checkpoint slots after market close."""
    try:
        result = await reconcile_missing_checkpoints()
        print(
            f"[EOD-RECON] done | date={result.get('date')} "
            f"filled={result.get('filled_checkpoint_ids')} "
            f"failed={result.get('failed_checkpoint_ids')}"
        )
    except Exception as exc:
        print(f"[EOD-RECON] failed: {exc}")


scheduler.add_job(
    _run_eod_reconcile,
    CronTrigger(timezone=SCHEDULER_TZ, day_of_week="mon-fri", hour=15, minute=31),
    id="eod_reconcile_1531",
    replace_existing=True,
)

scheduler.add_job(
    _run_eod_reconcile,
    CronTrigger(timezone=SCHEDULER_TZ, day_of_week="mon-fri", hour=15, minute=36),
    id="eod_reconcile_1536",
    replace_existing=True,
)


async def _run_daily_check():
    """After the close jobs: alert if today's checkpoints or AI snapshots are missing (see services/alerts.py)."""
    today_ist = datetime.now(IST).date()
    if not is_nse_trading_day(today_ist):
        return
    result = await run_daily_check()
    print(f"[DAILY-CHECK] status={result.get('status')} missing={result.get('missing')} alert={result.get('alert')}")


scheduler.add_job(
    _run_daily_check,
    CronTrigger(timezone=SCHEDULER_TZ, day_of_week="mon-fri", hour=15, minute=42),
    id="daily_check_1542",
    replace_existing=True,
    misfire_grace_time=1800,
    coalesce=True,
)


async def _run_startup_eod_backfill():
    """Fill latest EOD cache on startup if the scheduled 15:30 run was missed."""
    try:
        summary = await ensure_latest_eod_cache_for_startup()
        print(
            f"[EOD-BOOTSTRAP] date={summary.get('date')} "
            f"existing={len(summary.get('existing_symbols', []))} "
            f"retried={len(summary.get('retried_symbols', []))} "
            f"saved={len(summary.get('saved_symbols', []))} "
            f"fallback={len(summary.get('fallback_symbols', []))}"
        )
    except Exception as exc:
        print(f"[EOD-BOOTSTRAP] failed: {exc}")


async def _run_startup_career_pulse_backfill():
    try:
        summary = start_week_report_on_startup()
        print(f"[LEARNING-REPORT-BOOTSTRAP] {summary}")
    except Exception as exc:
        print(f"[LEARNING-REPORT-BOOTSTRAP] failed: {exc}")


async def _run_startup_tools_radar_backfill():
    try:
        summary = start_tools_radar_on_startup()
        print(f"[TOOLS-RADAR-BOOTSTRAP] {summary}")
    except Exception as exc:
        print(f"[TOOLS-RADAR-BOOTSTRAP] failed: {exc}")


async def _run_startup_stack_review_backfill():
    try:
        summary = start_stack_review_on_startup()
        print(f"[STACK-REVIEW-BOOTSTRAP] {summary}")
    except Exception as exc:
        print(f"[STACK-REVIEW-BOOTSTRAP] failed: {exc}")


async def _run_startup_ai_snapshot_backfill():
    try:
        summary = await ensure_missed_intraday_ai_snapshots()
        print(f"[AI-SNAPSHOT-BOOTSTRAP] {summary}")
    except Exception as exc:
        print(f"[AI-SNAPSHOT-BOOTSTRAP] failed: {exc}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    env_label = "DEV" if settings.is_dev else "PROD"
    print(f"\n{'=' * 55}")
    print(f"  Trade-Craft API  |  {env_label}  |  {settings.app_env.upper()}")
    print(f"{'=' * 55}\n")
    scheduler.start()
    print(f"[SCHEDULER] started with {len(CHECKPOINT_SCHEDULE)} checkpoint jobs (IST, Mon-Fri)")
    print(f"[SCHEDULER] started with {len(AI_SNAPSHOT_SCHEDULE)} saved AI snapshot jobs (IST, Mon-Fri)")
    print(f"[SCHEDULER] started with {len(CAREER_PULSE_SCHEDULE)} learning report check jobs (IST, daily; weekly report)")
    print("[SCHEDULER] external checkpoint wake/capture endpoints ready for GitHub Actions")
    if keepalive_enabled() and keepalive_base_url():
        print(f"[SCHEDULER] market-hours keepalive on: self-ping every {KEEPALIVE_EVERY_MINUTES} min, 08:30-15:45 IST on trading days")
    else:
        print("[SCHEDULER] market-hours keepalive off (dev server by default, MARKET_KEEPALIVE=off, or no RENDER_EXTERNAL_URL)")
    await _run_startup_eod_backfill()
    await _run_startup_career_pulse_backfill()
    await _run_startup_tools_radar_backfill()
    await _run_startup_stack_review_backfill()
    await _run_startup_ai_snapshot_backfill()
    yield
    scheduler.shutdown()
    print("[SCHEDULER] stopped")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Intraday NIFTY 50 analyzer with checkpoint snapshot board",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyze_router)
app.include_router(checkpoints_router)
app.include_router(learning_report_router)
app.include_router(finance_router)
app.include_router(tools_radar_router)
app.include_router(stack_review_router)


def _require_cron_secret(x_checkpoint_cron_secret: str | None) -> None:
    expected = (settings.checkpoint_cron_secret or "").strip()
    provided = (x_checkpoint_cron_secret or "").strip()

    if not expected:
        raise HTTPException(status_code=503, detail="CHECKPOINT_CRON_SECRET is not configured.")
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid checkpoint cron secret.")


@app.get("/health", tags=["system"])
async def health_check():
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    return {
        "status": "ok",
        "app": settings.app_name,
        "app_version": settings.app_version,
        "channel": settings.release_channel,
        "build_label": settings.build_label,
        "git_branch": settings.git_branch or None,
        "git_commit": settings.short_commit,
        "scheduler": "running" if scheduler.running else "stopped",
        "next_jobs": [
            {"id": job.id, "next_run": str(job.next_run_time)}
            for job in scheduler.get_jobs()
        ],
        "server_time_ist": now_ist,
        "alerts": "on" if (alerts_configured() and alerts_allowed_here()) else "off",
        "daily_check": last_daily_check(),
    }


@app.post("/api/v1/alerts/test", tags=["system"])
async def alerts_test(
    x_checkpoint_cron_secret: str | None = Header(default=None, alias="X-Checkpoint-Cron-Secret"),
):
    """Send one test alert, to check the Telegram settings. Needs the cron secret."""
    _require_cron_secret(x_checkpoint_cron_secret)
    return await send_alert("test alert. If you can read this, failure alerts are set up.")


@app.post("/api/v1/alerts/daily-check", tags=["system"])
async def alerts_daily_check(
    x_checkpoint_cron_secret: str | None = Header(default=None, alias="X-Checkpoint-Cron-Secret"),
):
    """Run the end-of-day missing-data check now. Needs the cron secret."""
    _require_cron_secret(x_checkpoint_cron_secret)
    return await run_daily_check()


@app.get("/health/keepalive", tags=["system"])
async def health_keepalive(
    x_checkpoint_cron_secret: str | None = Header(default=None, alias="X-Checkpoint-Cron-Secret"),
):
    """
    Secure keepalive for GitHub Actions.

    Wakes Render, pings Supabase Auth, and touches Upstash Redis so free-tier
    services stay active during long breaks from manual app usage.
    """
    _require_cron_secret(x_checkpoint_cron_secret)

    supabase = await ping_supabase_auth()
    upstash = await ping_upstash_redis()
    checks = [supabase, upstash]
    required_checks = [item for item in checks if not item.get("skipped")]
    ok = all(item.get("ok") for item in required_checks) if required_checks else False

    return {
        "status": "ok" if ok else "degraded",
        "purpose": "free-tier keepalive",
        "server_time_ist": datetime.now(IST).isoformat(),
        "checks": {
            "supabase_auth": supabase,
            "upstash_redis": upstash,
        },
    }


@app.post("/api/v1/career-pulse/cron-generate", tags=["career-pulse"])
async def career_pulse_cron_generate(
    x_checkpoint_cron_secret: str | None = Header(default=None, alias="X-Checkpoint-Cron-Secret"),
    force: bool = Query(default=False),
):
    """Secure endpoint for GitHub Actions. Generates the weekly Data & AI Pulse
    learning strategy report (skips when this week's report already exists)."""
    _require_cron_secret(x_checkpoint_cron_secret)
    return await generate_learning_report(force=force, trigger="github-actions")


@app.post("/api/v1/tools-radar/cron-generate", tags=["tools-radar"])
async def tools_radar_cron_generate(
    x_checkpoint_cron_secret: str | None = Header(default=None, alias="X-Checkpoint-Cron-Secret"),
    force: bool = Query(default=False),
):
    """Secure endpoint for GitHub Actions. Starts the Tools Radar daily run in the
    background (latest finds; weekly edition when missing) and returns at once."""
    _require_cron_secret(x_checkpoint_cron_secret)
    return start_tools_radar_from_cron(force=force)


@app.post("/api/v1/stack-review/cron-generate", tags=["stack-review"])
async def stack_review_cron_generate(
    x_checkpoint_cron_secret: str | None = Header(default=None, alias="X-Checkpoint-Cron-Secret"),
    force: bool = Query(default=False),
):
    """Secure endpoint for GitHub Actions. Starts the monthly stack review in the
    background (skips when this month's review exists) and returns at once."""
    _require_cron_secret(x_checkpoint_cron_secret)
    if force:
        return start_stack_review_from_cron(force=True)
    return start_stack_review_on_startup()


@app.get("/api/v1/ai-snapshot/cron-generate", tags=["ai-snapshot"])
async def ai_snapshot_cron_generate(
    snapshot_id: str = Query(..., description="1000 (morning) or 1430 (afternoon) IST"),
    force: bool = Query(default=False),
    x_checkpoint_cron_secret: str | None = Header(default=None, alias="X-Checkpoint-Cron-Secret"),
):
    """Secure endpoint for GitHub Actions to wake Render and capture scheduled AI snapshots."""
    _require_cron_secret(x_checkpoint_cron_secret)

    valid_ids = {"1000", "1430"}
    if snapshot_id not in valid_ids:
        raise HTTPException(status_code=400, detail=f"Invalid snapshot_id. Use one of: {sorted(valid_ids)}")

    now_ist = datetime.now(IST)
    today_ist = now_ist.date()
    if not is_nse_trading_day(today_ist):
        return {"status": "skipped", "reason": "non_trading_day", "snapshot_id": snapshot_id}

    # GitHub's scheduler often starts this job hours early or late. Only capture
    # inside the slot's own window so a "10:00" snapshot really shows ~10:00.
    from routers.analyze import ai_snapshot_window_status

    window = ai_snapshot_window_status(snapshot_id, now_ist)
    if window != "open" and not force:
        return {
            "status": "skipped",
            "reason": window,
            "snapshot_id": snapshot_id,
            "now_ist": now_ist.strftime("%Y-%m-%d %H:%M"),
        }

    date_str = today_ist.strftime("%Y-%m-%d")
    if not force:
        from routers.analyze import AI_DECISION_SYMBOLS, _load_scheduled_ai_snapshot

        probe = _load_scheduled_ai_snapshot(date_str, AI_DECISION_SYMBOLS[0], snapshot_id)
        if probe and str(probe.get("analysis_status", "")).lower() != "fallback":
            return {"status": "skipped", "reason": "already_captured", "snapshot_id": snapshot_id, "date": date_str}

    summary = await run_ai_snapshot_for_all_symbols(snapshot_id)
    return {"status": "captured", **summary}


@app.get("/api/v1/ai-snapshot/cron-eod", tags=["ai-snapshot"])
async def ai_snapshot_cron_eod(
    force: bool = Query(default=False),
    x_checkpoint_cron_secret: str | None = Header(default=None, alias="X-Checkpoint-Cron-Secret"),
):
    """
    Secure endpoint for GitHub Actions to save the EOD outlook.
    It always targets the last closed session (before 15:30 IST that is the
    previous trading day), so an early or late run can't save a half-day outlook.
    """
    _require_cron_secret(x_checkpoint_cron_secret)

    summary = await run_eod_ai_for_all_symbols(force=force)
    return {"status": "captured", **summary}
