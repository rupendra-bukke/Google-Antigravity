"""
Monthly stack review for the "About this app" page.

Once a month the backend checks every part of the app's stack against today's
market and writes a keep / upgrade / replace verdict for each part:

1. Facts gathered without AI (free, no keys):
   - the package versions the app uses (backend requirements.txt on disk,
     frontend package.json from the public repo) against the newest release on
     PyPI and npm;
   - the official free-plan page check that Tools Radar already saves daily
     (services/tools_radar_freetier.py), read only;
   - recent news headlines per part (Google News RSS, last 35 days).
2. One Gemini call (JSON mode, no web search) turns those facts into verdicts,
   alternatives and "make it more professional" steps. If Gemini fails, a
   rule-based report is saved instead (version gaps only) and retried later.

The report is saved in Upstash per month (IST). The page reads the cache only.
It is public (shown on a portfolio page), so it holds only facts about public
tools: no secrets, emails, personal data or Finance contents.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus

import httpx
import pytz

from config import settings
from services.ai_decision import (
    GEMINI_BASE,
    _extract_json,
    _fetch_single_news_feed,
    _normalize_headline,
    _repair_json,
    _upstash_base,
    cache_get,
    cache_set,
    gemini_headers,
    redact_secrets,
)

logger = logging.getLogger(__name__)

IST = pytz.timezone("Asia/Kolkata")

KEY_PREFIX = "stack_review:v1:"
MONTH_TTL_SECONDS = 60 * 60 * 24 * 100        # each month kept ~3 months
LATEST_TTL_SECONDS = 60 * 60 * 24 * 400       # last good report kept a year
HISTORY_TTL_SECONDS = 60 * 60 * 24 * 800
LOCK_TTL_SECONDS = 60 * 10
ATTEMPT_COOLDOWN_SECONDS = 60 * 60 * 6        # after a failed or rules-only try
MANUAL_COOLDOWN_SECONDS = 60 * 60 * 6
GENERATE_AFTER_HOUR_IST = 8                   # new review from the 1st, 08:00 IST
HISTORY_KEEP = 12

REVIEW_MODELS = ["gemini-2.5-flash"]
GEMINI_TIMEOUT_SECONDS = 150
GEMINI_RETRY_DELAYS = (10.0, 30.0)

VERDICTS = ("KEEP", "UPGRADE", "REPLACE")
EFFORTS = ("SMALL", "MEDIUM", "LARGE")
OVERALL = ("KEEP_AS_IS", "SMALL_UPGRADES", "PLAN_CHANGES")

REPO_RAW = (
    "https://raw.githubusercontent.com/rupendra-bukke/google-antigravity/{branch}"
    "/web-app-dev/stock-intelligence-app/frontend/package.json"
)
REQUIREMENTS_PATH = Path(__file__).resolve().parents[1] / "requirements.txt"
_UA = "Mozilla/5.0 (compatible; TradeCraftStackReview/1.0)"

# Each part of the stack that gets a verdict. "packages" are checked against
# PyPI / npm; "freetier_id" links to the Tools Radar official free-plan check.
STACK: list[dict] = [
    {"id": "frontend", "name": "Next.js + React", "layer": "Frontend",
     "role": "Website framework: every page, routing and the /api proxy to the backend.",
     "packages": [("npm", "next"), ("npm", "react"), ("npm", "react-dom")],
     "news_query": '"Next.js" (release OR "end of life" OR security OR "support")'},
    {"id": "styling", "name": "Tailwind CSS", "layer": "Frontend",
     "role": "Styling for the dark trading-desk look.",
     "packages": [("npm", "tailwindcss")],
     "news_query": '"Tailwind CSS" (release OR v4 OR upgrade)'},
    {"id": "charts", "name": "TradingView Lightweight Charts", "layer": "Frontend",
     "role": "Candlestick and market-move charts.",
     "packages": [("npm", "lightweight-charts")],
     "news_query": '"lightweight-charts" OR "TradingView Lightweight Charts"'},
    {"id": "vercel", "name": "Vercel (Hobby)", "layer": "Hosting",
     "role": "Hosts the website: a dev preview link and the live link.",
     "freetier_id": "vercel",
     "news_query": 'Vercel (Hobby OR pricing OR "free plan" OR Next.js hosting)'},
    {"id": "backend", "name": "FastAPI + Uvicorn (Python)", "layer": "Backend",
     "role": "The API: market analysis, checkpoints, reports and scheduled jobs.",
     "packages": [("pypi", "fastapi"), ("pypi", "uvicorn"), ("pypi", "httpx")],
     "news_query": 'FastAPI (release OR Python OR "Pydantic")'},
    {"id": "render", "name": "Render (free web service)", "layer": "Hosting",
     "role": "Runs the Python backend, one service for prod and one for dev.",
     "freetier_id": "render",
     "news_query": '"Render.com" OR (Render hosting (pricing OR "free tier"))'},
    {"id": "market_data", "name": "Yahoo Finance via yfinance", "layer": "Data",
     "role": "Free market candles for NIFTY 50, BANK NIFTY, SENSEX and watchlist stocks.",
     "packages": [("pypi", "yfinance")],
     "news_query": 'yfinance OR ("Yahoo Finance" API) (blocked OR rate limit OR change)'},
    {"id": "data_processing", "name": "pandas + NumPy", "layer": "Data",
     "role": "Indicators (EMA, RSI, VWAP, MACD, Bollinger) and multi-timeframe signals.",
     "packages": [("pypi", "pandas"), ("pypi", "numpy")],
     "news_query": 'pandas (release OR "3.0") OR Polars dataframe'},
    {"id": "auth", "name": "Supabase Auth", "layer": "Auth",
     "role": "Sign-in for the app; the backend checks each request's login token.",
     "packages": [("npm", "@supabase/supabase-js")],
     "freetier_id": "supabase",
     "news_query": 'Supabase (Auth OR pricing OR "free plan" OR pause)'},
    {"id": "storage", "name": "Upstash Redis", "layer": "Storage",
     "role": "Saved checkpoints, AI snapshots, weekly and monthly reports, settings.",
     "freetier_id": "upstash",
     "news_query": 'Upstash (Redis OR pricing OR "free tier")'},
    {"id": "ai", "name": "Google Gemini API", "layer": "AI",
     "role": "AI market analysis, the weekly Data & AI Pulse, Tools Radar picks and this review.",
     "freetier_id": "gemini",
     "news_query": '"Gemini API" ("free tier" OR pricing OR model OR deprecation)'},
    {"id": "scheduling", "name": "Scheduling: APScheduler + GitHub Actions + Vercel Cron", "layer": "Operations",
     "role": "Timed jobs: checkpoints, AI snapshots, reports, keepalive and wake-ups (four schedulers today).",
     "packages": [("pypi", "apscheduler")],
     "freetier_id": "github",
     "news_query": '("GitHub Actions" schedule OR "Vercel Cron" OR APScheduler)'},
    {"id": "quality", "name": "Tests and CI (pytest, Vitest, GitHub Actions)", "layer": "Operations",
     "role": "Checks every push: Python tests, TypeScript check and frontend tests.",
     "packages": [("npm", "vitest"), ("npm", "typescript")],
     "news_query": 'Vitest (release OR "4.0") OR "TypeScript 6"'},
    {"id": "sheets", "name": "Google Sheets API (private page)", "layer": "Data",
     "role": "A private, owner-only page reads one Google Sheet through a read-only service account.",
     "packages": [("pypi", "google-auth")],
     "news_query": '"Google Sheets API" (change OR quota OR deprecation)'},
]

PROMPT = """You are a senior software architect reviewing a small personal web app's
technology stack for its owner, a BI developer / data analyst who builds it on free tiers.
The review is also shown publicly as a portfolio piece, so be professional and specific.

TODAY: {today} (IST). REVIEW MONTH: {month}.

THE APP
Trade-Craft: an Indian stock market intelligence web app (NIFTY 50, BANK NIFTY, SENSEX).
Pages: Tools Radar, Trading Desk (live analysis + AI decision + 7 daily checkpoints),
Watchlist, History, Data & AI Pulse (weekly learning report), a private owner-only page,
Settings and About this app. Runs fully on free plans; one owner uses it; sign-ups are off.

FACTS CHECKED TODAY (use these; do not invent other facts about versions or pricing)
{facts_block}

YOUR TASK
For EVERY stack part above (same ids, same order) decide:
- KEEP: still a good choice, nothing important to change now.
- UPGRADE: keep the tool but move to a newer version or change how it is used.
- REPLACE: move to a different tool. Only when there is a strong reason (discontinued,
  free plan removed or no longer fits, a clearly better free option for THIS app, security).
A version that is one or more major releases behind usually means UPGRADE.
Give 1-2 alternatives per part: real, well-known tools with a free tier that would fit this
app. Say in a few words why each could be better. You may use your own knowledge for
alternatives, but never claim a price or limit that is not in the facts.
Then give up to 6 "professional polish" steps that would make the app look and run like a
professional product (for example monitoring, error tracking, tests, one scheduler,
docs, accessibility), each with why and a first step.
Finally answer plainly: is this custom app still worth running as it is, or should any
part move to an existing service? Answer in "still_worth_running".

STYLE: simple, direct English. Short sentences. No hype. Be honest when evidence is thin.

Reply ONLY with one JSON object:
{{
  "headline": "one sentence overall verdict",
  "overall": "KEEP_AS_IS | SMALL_UPGRADES | PLAN_CHANGES",
  "summary": ["3 to 5 short points"],
  "components": [
    {{"id": "<id>", "verdict": "KEEP|UPGRADE|REPLACE", "reason": "1-2 sentences",
      "action": "the next concrete step, or empty for KEEP", "effort": "SMALL|MEDIUM|LARGE",
      "alternatives": [{{"name": "...", "why": "..."}}]}}
  ],
  "top_actions": ["up to 3 most valuable steps, in order"],
  "professional_polish": [{{"title": "...", "why": "...", "first_step": "..."}}],
  "still_worth_running": "2-4 sentences"
}}
"""


class GeminiQuotaError(RuntimeError):
    """Gemini answered 429."""


_BACKGROUND_TASKS: set[asyncio.Task] = set()


# ── Time helpers ──────────────────────────────────────────────────────────────

def _ist_now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(IST)


def month_id(ist_now: datetime) -> str:
    return ist_now.strftime("%Y-%m")


def next_scheduled(ist_now: datetime) -> datetime:
    first = IST.localize(datetime(ist_now.year, ist_now.month, 1, GENERATE_AFTER_HOUR_IST))
    if first > ist_now:
        return first
    year, month = (ist_now.year + 1, 1) if ist_now.month == 12 else (ist_now.year, ist_now.month + 1)
    return IST.localize(datetime(year, month, 1, GENERATE_AFTER_HOUR_IST))


def _before_monthly_slot(ist_now: datetime) -> bool:
    return ist_now.day == 1 and ist_now.hour < GENERATE_AFTER_HOUR_IST


# ── Redis helpers ─────────────────────────────────────────────────────────────

def _key(name: str) -> str:
    return f"{KEY_PREFIX}{name}"


def _redis_cmd(*args: object) -> object | None:
    from services.ai_decision import _upstash_headers

    base = _upstash_base()
    if not base:
        return None
    try:
        resp = httpx.post(
            f"{base}/pipeline",
            headers={**_upstash_headers(), "Content-Type": "application/json"},
            content=json.dumps([[str(a) for a in args]]),
            timeout=5,
        )
        data = resp.json()
        if isinstance(data, list) and data:
            return data[0].get("result")
    except Exception:
        return None
    return None


def _acquire(name: str, ttl: int) -> bool:
    if not _upstash_base():
        return True
    return _redis_cmd("SET", _key(name), datetime.now(timezone.utc).isoformat(), "NX", "EX", ttl) == "OK"


def _release(name: str) -> None:
    _redis_cmd("DEL", _key(name))


def _ttl(name: str) -> int:
    try:
        return max(int(_redis_cmd("TTL", _key(name))), 0)
    except (TypeError, ValueError):
        return 0


def _load(name: str):
    raw = cache_get(_key(name))
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None


def _save(name: str, value, ttl: int) -> None:
    cache_set(_key(name), json.dumps(value), ttl)


# ── Text helpers ──────────────────────────────────────────────────────────────

def _text(value: object, limit: int) -> str:
    if value is None:
        return ""
    text = re.sub(r"\s+", " ", str(value)).strip()
    text = re.sub(r"<[^>]+>", "", text)
    return text[:limit]


def _pick(value: object, allowed: tuple[str, ...], default: str) -> str:
    candidate = _text(value, 40).upper().replace(" ", "_").replace("-", "_")
    return candidate if candidate in allowed else default


def _text_list(value: object, items: int, chars: int) -> list[str]:
    if not isinstance(value, list):
        return []
    out = [_text(v, chars) for v in value if _text(v, chars)]
    return out[:items]


# ── Versions ──────────────────────────────────────────────────────────────────

def parse_version(raw: str) -> tuple[int, ...]:
    """'^2.100.1' -> (2, 100, 1); '14.2.35' -> (14, 2, 35); '' -> ()."""
    match = re.search(r"\d+(?:\.\d+)*", raw or "")
    if not match:
        return ()
    return tuple(int(p) for p in match.group(0).split(".")[:3])


def version_gap(used: str, latest: str) -> str:
    """CURRENT | PATCH | MINOR | MAJOR | UNKNOWN. For 0.x packages a minor step counts as MINOR."""
    u, l = parse_version(used), parse_version(latest)
    if not u or not l:
        return "UNKNOWN"
    u = u + (0,) * (3 - len(u))
    l = l + (0,) * (3 - len(l))
    if u >= l:
        return "CURRENT"
    if u[0] != l[0]:
        return "MAJOR"
    if u[1] != l[1]:
        return "MINOR"
    return "PATCH"


def read_requirements(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        line = line.split("#", 1)[0].strip()
        match = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*==\s*([^\s;]+)", line)
        if match:
            out[match.group(1).lower()] = match.group(2)
    return out


def read_package_json(text: str) -> dict[str, str]:
    try:
        data = json.loads(text or "{}")
    except json.JSONDecodeError:
        return {}
    out: dict[str, str] = {}
    for section in ("dependencies", "devDependencies"):
        for name, ver in (data.get(section) or {}).items():
            out[name.lower()] = str(ver).lstrip("^~=")
    return out


async def _latest_version(client: httpx.AsyncClient, registry: str, name: str) -> str:
    try:
        if registry == "pypi":
            resp = await client.get(f"https://pypi.org/pypi/{name}/json")
            return str(resp.json()["info"]["version"]) if resp.status_code == 200 else ""
        resp = await client.get(f"https://registry.npmjs.org/{name.replace('/', '%2F')}/latest")
        return str(resp.json()["version"]) if resp.status_code == 200 else ""
    except Exception:
        return ""


async def collect_versions(client: httpx.AsyncClient) -> dict[str, dict]:
    """{package: {registry, used, latest, gap}} for every package in STACK."""
    try:
        backend_used = read_requirements(REQUIREMENTS_PATH.read_text(encoding="utf-8"))
    except OSError:
        backend_used = {}
    frontend_used: dict[str, str] = {}
    branch = "dev" if settings.is_dev else "main"
    try:
        resp = await client.get(REPO_RAW.format(branch=branch))
        if resp.status_code == 200:
            frontend_used = read_package_json(resp.text)
    except Exception:
        pass

    wanted = [(reg, name) for part in STACK for reg, name in part.get("packages", [])]
    latest = await asyncio.gather(*[_latest_version(client, reg, name) for reg, name in wanted])
    out: dict[str, dict] = {}
    for (reg, name), newest in zip(wanted, latest):
        used = (backend_used if reg == "pypi" else frontend_used).get(name.lower(), "")
        out[name] = {"registry": reg, "used": used, "latest": newest, "gap": version_gap(used, newest)}
    return out


# ── Free-plan check (from Tools Radar, read only) ────────────────────────────

def collect_freetier() -> dict[str, dict]:
    """{tool_id: {status, pages}} from the Tools Radar daily official-page check."""
    try:
        from services import tools_radar_freetier as freetier

        summary = freetier.load_summary() or {}
        changes = freetier.recent_changes(days=40)
    except Exception:
        return {}
    out: dict[str, dict] = {}
    for tool in summary.get("tools") or []:
        pages = tool.get("pages") or []
        statuses = {p.get("status") for p in pages}
        status = "CHANGED" if "CHANGED" in statuses else ("UNCHANGED" if statuses & {"UNCHANGED", "BASELINE"} else "UNREADABLE")
        tool_changes = [c for c in changes if c.get("tool_id") == tool.get("id")]
        out[str(tool.get("id"))] = {
            "status": status,
            "checked_at": summary.get("checked_at", ""),
            "changes": [
                {"date": c.get("date", ""), "label": _text(c.get("label"), 80),
                 "added": [_text(a, 160) for a in (c.get("added") or [])[:3]],
                 "removed": [_text(r, 160) for r in (c.get("removed") or [])[:3]]}
                for c in tool_changes[:3]
            ],
        }
    return out


# ── News ──────────────────────────────────────────────────────────────────────

def _news_url(query: str) -> str:
    return f"https://news.google.com/rss/search?q={quote_plus(query + ' when:35d')}&hl=en-US&gl=US&ceid=US:en"


async def collect_news(client: httpx.AsyncClient, ist_now: datetime) -> dict[str, list[dict]]:
    cutoff = ist_now.astimezone(timezone.utc) - timedelta(days=35)
    results = await asyncio.gather(*[
        _fetch_single_news_feed(client, part["id"], _news_url(part["news_query"])) for part in STACK
    ], return_exceptions=True)
    out: dict[str, list[dict]] = {}
    for part, items in zip(STACK, results):
        seen: set[str] = set()
        picked: list[dict] = []
        for item in items if isinstance(items, list) else []:
            title = _text(item.get("title"), 200)
            key = _normalize_headline(title)
            if not title or key in seen:
                continue
            published = item.get("published_at") or ""
            try:
                if published and datetime.fromisoformat(published) < cutoff:
                    continue
            except ValueError:
                pass
            link = str(item.get("link") or "")
            seen.add(key)
            picked.append({
                "title": title,
                "date": published[:10],
                "link": link if link.startswith("https://") else "",
            })
            if len(picked) >= 4:
                break
        out[part["id"]] = picked
    return out


# ── Facts block, fallback and sanitising ─────────────────────────────────────

def facts_block(versions: dict, freetier: dict, news: dict) -> str:
    lines: list[str] = []
    for part in STACK:
        lines.append(f"[{part['id']}] {part['name']} ({part['layer']}): {part['role']}")
        for _reg, name in part.get("packages", []):
            v = versions.get(name) or {}
            lines.append(f"  - package {name}: in use {v.get('used') or 'unknown'}, newest {v.get('latest') or 'unknown'} ({v.get('gap', 'UNKNOWN')})")
        ft = freetier.get(part.get("freetier_id", "")) if part.get("freetier_id") else None
        if ft:
            lines.append(f"  - official free-plan page check: {ft['status']}")
            for c in ft.get("changes", []):
                lines.append(f"    changed {c['date']} on {c['label']}: added {c['added']} removed {c['removed']}")
        for n in news.get(part["id"], [])[:3]:
            lines.append(f"  - news {n['date'] or 'undated'}: {n['title']}")
    return "\n".join(lines)


def _part_packages(part: dict, versions: dict) -> list[dict]:
    rows = []
    for reg, name in part.get("packages", []):
        v = versions.get(name) or {}
        rows.append({"name": name, "registry": reg, "used": v.get("used", ""), "latest": v.get("latest", ""), "gap": v.get("gap", "UNKNOWN")})
    return rows


def rules_review(versions: dict, freetier: dict) -> dict:
    """Used when Gemini is not available: verdicts from version gaps and free-plan changes only."""
    components = []
    for part in STACK:
        pkgs = _part_packages(part, versions)
        behind = [p for p in pkgs if p["gap"] == "MAJOR"]
        ft = freetier.get(part.get("freetier_id", "")) if part.get("freetier_id") else None
        if behind:
            names = ", ".join(f"{p['name']} {p['used']} -> {p['latest']}" for p in behind)
            components.append({"id": part["id"], "verdict": "UPGRADE", "effort": "MEDIUM",
                               "reason": f"A newer major version is out: {names}.",
                               "action": "Read the upgrade guide and try the new version on dev first.",
                               "alternatives": []})
        elif ft and ft.get("status") == "CHANGED":
            components.append({"id": part["id"], "verdict": "KEEP", "effort": "SMALL",
                               "reason": "The official free-plan page changed recently. Check that the free limits still fit.",
                               "action": "Read the free-plan page and compare with how the app uses it.",
                               "alternatives": []})
        else:
            components.append({"id": part["id"], "verdict": "KEEP", "effort": "SMALL",
                               "reason": "No major version gap or free-plan change found this month.",
                               "action": "", "alternatives": []})
    upgrades = sum(1 for c in components if c["verdict"] == "UPGRADE")
    return {
        "headline": "Automatic check only this month: versions and free-plan pages, no AI write-up yet.",
        "overall": "SMALL_UPGRADES" if upgrades else "KEEP_AS_IS",
        "summary": [f"{upgrades} part(s) have a newer major version available."] if upgrades else ["Nothing urgent found by the automatic check."],
        "components": components,
        "top_actions": [],
        "professional_polish": [],
        "still_worth_running": "",
    }


def sanitize_review(parsed: dict) -> dict:
    by_id = {}
    for item in parsed.get("components") or []:
        if isinstance(item, dict) and item.get("id"):
            by_id[str(item["id"]).strip()] = item
    components = []
    for part in STACK:
        raw = by_id.get(part["id"]) or {}
        alternatives = []
        for alt in (raw.get("alternatives") or [])[:2]:
            if isinstance(alt, dict) and _text(alt.get("name"), 60):
                alternatives.append({"name": _text(alt.get("name"), 60), "why": _text(alt.get("why"), 220)})
        components.append({
            "id": part["id"],
            "verdict": _pick(raw.get("verdict"), VERDICTS, "KEEP"),
            "reason": _text(raw.get("reason"), 400) or "Not assessed this month.",
            "action": _text(raw.get("action"), 300),
            "effort": _pick(raw.get("effort"), EFFORTS, "SMALL"),
            "alternatives": alternatives,
        })
    polish = []
    for item in (parsed.get("professional_polish") or [])[:6]:
        if isinstance(item, dict) and _text(item.get("title"), 100):
            polish.append({"title": _text(item.get("title"), 100), "why": _text(item.get("why"), 260),
                           "first_step": _text(item.get("first_step"), 260)})
    return {
        "headline": _text(parsed.get("headline"), 240),
        "overall": _pick(parsed.get("overall"), OVERALL, "SMALL_UPGRADES"),
        "summary": _text_list(parsed.get("summary"), 5, 260),
        "components": components,
        "top_actions": _text_list(parsed.get("top_actions"), 3, 260),
        "professional_polish": polish,
        "still_worth_running": _text(parsed.get("still_worth_running"), 700),
    }


def _attach_facts(review: dict, versions: dict, freetier: dict, news: dict) -> dict:
    """Add the checked facts to each component so the page can show the evidence."""
    for comp in review["components"]:
        part = next(p for p in STACK if p["id"] == comp["id"])
        comp.update({
            "name": part["name"],
            "layer": part["layer"],
            "role": part["role"],
            "packages": _part_packages(part, versions),
            "free_plan": (freetier.get(part.get("freetier_id", "")) or {}).get("status", "") if part.get("freetier_id") else "",
            "news": news.get(part["id"], [])[:3],
        })
    return review


# ── Gemini ────────────────────────────────────────────────────────────────────

async def _call_gemini(prompt: str, api_key: str) -> tuple[str, str]:
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 16000,
            "response_mime_type": "application/json",
            "thinkingConfig": {"thinkingBudget": 2048},
        },
    }
    last_error: Exception | None = None
    async with httpx.AsyncClient(timeout=GEMINI_TIMEOUT_SECONDS) as client:
        for model in REVIEW_MODELS:
            for attempt in range(len(GEMINI_RETRY_DELAYS) + 1):
                try:
                    resp = await client.post(GEMINI_BASE.format(model=model), json=payload, headers=gemini_headers(api_key))
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = exc
                    if attempt < len(GEMINI_RETRY_DELAYS):
                        await asyncio.sleep(GEMINI_RETRY_DELAYS[attempt])
                        continue
                    break
                if resp.status_code == 429:
                    raise GeminiQuotaError("Gemini quota/rate limit (429)")
                if resp.status_code in (500, 502, 503, 504):
                    last_error = RuntimeError(f"Gemini busy ({resp.status_code}) on {model}")
                    if attempt < len(GEMINI_RETRY_DELAYS):
                        await asyncio.sleep(GEMINI_RETRY_DELAYS[attempt])
                        continue
                    break
                if resp.status_code == 404:
                    last_error = RuntimeError(f"{model} not available (404)")
                    break
                resp.raise_for_status()
                candidates = resp.json().get("candidates") or []
                if not candidates:
                    raise RuntimeError("Gemini returned no candidates")
                parts = (candidates[0].get("content") or {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                if not text.strip():
                    raise RuntimeError("Gemini returned empty text")
                return text, model
    raise last_error or RuntimeError("No Gemini model answered")


def _parse_json(raw: str) -> dict | None:
    candidate = _extract_json(raw)
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        data = _repair_json(candidate)
    return data if isinstance(data, dict) else None


# ── Public API ────────────────────────────────────────────────────────────────

def _counts(review: dict) -> dict:
    counts = {v: 0 for v in VERDICTS}
    for comp in review.get("components", []):
        counts[comp.get("verdict", "KEEP")] = counts.get(comp.get("verdict", "KEEP"), 0) + 1
    return counts


def get_stack_review_snapshot(now: datetime | None = None) -> dict:
    ist_now = _ist_now(now)
    this_month = month_id(ist_now)
    review = _load(f"month:{this_month}") or _load("latest")
    history = _load("history") or []
    return {
        "review": review,
        "is_current_month": bool(review) and review.get("month") == this_month,
        "history": history if isinstance(history, list) else [],
        "generating": bool(_upstash_base()) and _ttl("lock") > 0,
        "refresh_available_in_seconds": _ttl("manual_cooldown"),
        "next_scheduled_at_ist": next_scheduled(ist_now).isoformat(),
    }


async def generate_stack_review(now: datetime | None = None, force: bool = False, trigger: str = "cron") -> dict:
    ist_now = _ist_now(now)
    this_month = month_id(ist_now)

    if not force:
        if _before_monthly_slot(ist_now):
            return {"status": "skipped", "reason": "before_1st_0800_ist", "month": this_month}
        existing = _load(f"month:{this_month}")
        if existing and existing.get("mode") == "ai":
            return {"status": "skipped", "reason": "already_generated", "month": this_month}
        if _ttl("attempt_cooldown") > 0:
            return {"status": "skipped", "reason": "recent_attempt", "month": this_month}

    if not _acquire("lock", LOCK_TTL_SECONDS):
        return {"status": "skipped", "reason": "already_running", "month": this_month}

    started = datetime.now(timezone.utc)
    try:
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": _UA}, follow_redirects=True) as client:
            versions, news = await asyncio.gather(collect_versions(client), collect_news(client, ist_now))
        freetier = collect_freetier()

        mode, model, error = "ai", "", ""
        try:
            if not settings.gemini_api_key:
                raise RuntimeError("GEMINI_API_KEY not configured")
            prompt = PROMPT.format(
                today=ist_now.strftime("%Y-%m-%d"),
                month=this_month,
                facts_block=facts_block(versions, freetier, news),
            )
            raw, model = await _call_gemini(prompt, settings.gemini_api_key)
            parsed = _parse_json(raw)
            if not parsed or not parsed.get("components"):
                raise ValueError("Gemini reply was not a valid review")
            review = sanitize_review(parsed)
        except Exception as exc:
            error = _text(redact_secrets(exc), 240)
            logger.warning("[STACK-REVIEW] AI write-up failed, saving rules-only review: %s", error)
            mode = "rules"
            review = rules_review(versions, freetier)

        review = _attach_facts(review, versions, freetier, news)
        review.update({
            "month": this_month,
            "generated_at": ist_now.isoformat(),
            "trigger": trigger,
            "mode": mode,
            "model": model,
            "counts": _counts(review),
            "versions_checked": sum(1 for v in versions.values() if v.get("latest")),
            "news_checked": sum(len(v) for v in news.values()),
            "free_plan_checked_at": next((f.get("checked_at") for f in freetier.values() if f.get("checked_at")), ""),
            "duration_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
        })
        if error:
            review["note"] = "The AI write-up was not available this time, so this is the automatic check only. It retries in a few hours."

        existing = _load(f"month:{this_month}")
        # Never replace this month's AI review with a rules-only one.
        if not (mode == "rules" and existing and existing.get("mode") == "ai"):
            _save(f"month:{this_month}", review, MONTH_TTL_SECONDS)
            _save("latest", review, LATEST_TTL_SECONDS)
            history = [h for h in (_load("history") or []) if isinstance(h, dict) and h.get("month") != this_month]
            history.insert(0, {"month": this_month, "overall": review["overall"], "counts": review["counts"],
                               "headline": review["headline"], "mode": mode})
            _save("history", history[:HISTORY_KEEP], HISTORY_TTL_SECONDS)
        if mode == "rules" and not force:
            _acquire("attempt_cooldown", ATTEMPT_COOLDOWN_SECONDS)
        logger.warning("[STACK-REVIEW] saved %s | mode=%s counts=%s versions=%s news=%s",
                       this_month, mode, review["counts"], review["versions_checked"], review["news_checked"])
        return {"status": "saved", "month": this_month, "mode": mode, "counts": review["counts"], "error": error}
    except Exception as exc:
        safe = _text(redact_secrets(exc), 240)
        logger.warning("[STACK-REVIEW] failed: %s", safe)
        if not force:
            _acquire("attempt_cooldown", ATTEMPT_COOLDOWN_SECONDS)
        return {"status": "error", "month": this_month, "error": safe}
    finally:
        _release("lock")


def _start(coro) -> None:
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


def start_on_startup() -> dict:
    """On boot, start this month's review in the background if it is missing."""
    ist_now = _ist_now()
    if _before_monthly_slot(ist_now):
        return {"status": "skipped", "reason": "before_1st_0800_ist"}
    existing = _load(f"month:{month_id(ist_now)}")
    if existing and existing.get("mode") == "ai":
        return {"status": "skipped", "reason": "already_generated"}
    if _ttl("attempt_cooldown") > 0:
        return {"status": "skipped", "reason": "recent_attempt"}
    _start(generate_stack_review(trigger="startup"))
    return {"status": "started_in_background"}


def start_from_cron(force: bool = False) -> dict:
    """GitHub Actions: start in the background and answer at once."""
    if _upstash_base() and _ttl("lock") > 0:
        return {"status": "running"}
    _start(generate_stack_review(force=force, trigger="github-actions"))
    return {"status": "started"}


def request_manual_refresh() -> dict:
    if _upstash_base() and _ttl("lock") > 0:
        return {"status": "running"}
    if not _acquire("manual_cooldown", MANUAL_COOLDOWN_SECONDS):
        return {"status": "cooldown", "retry_in_seconds": _ttl("manual_cooldown")}
    _start(generate_stack_review(force=True, trigger="manual"))
    return {"status": "started"}
