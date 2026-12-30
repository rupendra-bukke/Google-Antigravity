"""
Weekly Data & AI Pulse: learning strategy report.

Once a week, one Gemini call with Google Search grounding researches recent AI
and data-platform developments, compares them with the profile and roadmap in
services/learning_profile.py, and returns a structured report that ends with a
clear decision on whether the learning strategy should change.

The report is cached in Upstash Redis per ISO week (IST). Page loads only read
the cache; Gemini runs from the daily cron (which skips once the week's report
exists), from a startup backfill in the background, or from the in-app Refresh
button (rate limited).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx
import pytz

from config import settings
from services import learning_profile as profile
from services.ai_decision import (
    GEMINI_BASE,
    _clean_news_text,
    _fetch_single_news_feed,
    _normalize_headline,
    _parse_news_dt,
    _extract_json,
    _repair_json,
    _upstash_base,
    _upstash_headers,
    cache_get,
    cache_set,
    gemini_headers,
    redact_secrets,
)

logger = logging.getLogger(__name__)

IST = pytz.timezone("Asia/Kolkata")

KEY_PREFIX = "learning_report:v1:"
WEEK_TTL_SECONDS = 60 * 60 * 24 * 21          # keep each week for 3 weeks
LATEST_TTL_SECONDS = 60 * 60 * 24 * 60        # last good report for 60 days
LOCK_TTL_SECONDS = 60 * 12                     # one generation at a time
ATTEMPT_COOLDOWN_SECONDS = 60 * 60 * 3         # after a failed scheduled try
MANUAL_COOLDOWN_SECONDS = 60 * 60 * 6          # in-app Refresh button
GENERATE_AFTER_HOUR_IST = 8                    # weekly report from Monday 08:00 IST

# Google Search grounding needs Gemini 2.x+ models (1.5 uses another tool).
REPORT_MODELS = ["gemini-2.5-flash"]

# Used only when the Google Search tool is refused (for example no free quota for
# grounding on this API key): the report is then built from dated news headlines.
FALLBACK_FEEDS: list[tuple[str, str]] = [
    ("AI-Models", "https://news.google.com/rss/search?q=(OpenAI+OR+Anthropic+OR+Gemini+OR+Llama)+model+release+when:7d&hl=en-US&gl=US&ceid=US:en"),
    ("AI-Agents", "https://news.google.com/rss/search?q=(AI+agents+OR+agentic+AI+OR+MCP+OR+multi-agent)+enterprise+when:7d&hl=en-US&gl=US&ceid=US:en"),
    ("Databricks", "https://news.google.com/rss/search?q=Databricks+when:7d&hl=en-US&gl=US&ceid=US:en"),
    ("Microsoft-Data", "https://news.google.com/rss/search?q=(Microsoft+Fabric+OR+%22Power+BI%22+OR+%22Azure+AI%22)+when:7d&hl=en-US&gl=US&ceid=US:en"),
    ("RAG-Vector", "https://news.google.com/rss/search?q=(RAG+OR+%22vector+database%22+OR+%22semantic+search%22)+AI+when:7d&hl=en-US&gl=US&ceid=US:en"),
    ("AI-Coding", "https://news.google.com/rss/search?q=(%22AI+coding%22+OR+Copilot+OR+%22data+engineering%22+AI)+when:7d&hl=en-US&gl=US&ceid=US:en"),
    ("AI-Governance", "https://news.google.com/rss/search?q=(%22AI+governance%22+OR+%22AI+evaluation%22+OR+%22AI+security%22)+when:7d&hl=en-US&gl=US&ceid=US:en"),
]

HEADLINES_RULES = """EVIDENCE FOR THIS RUN
Live web search is NOT available this run. Use ONLY the dated headlines below as evidence
for "developments". Do not add developments that are not in this list. Each development is
one specific headline: its title names the product, company, model or paper from that headline
(not a broad theme). source_url must be copied exactly from its headline line, and date from
its headline date.
Headlines are short, so be careful with GA / PREVIEW labels: if the headline does not make
it clear, use ANNOUNCED. Set period_note and evidence_note to say the report is based on
news headlines, not full research. If the headlines are thin, prefer NO_CHANGE.

HEADLINES (date | source | title | url):
{headlines_block}
"""


class GeminiQuotaError(RuntimeError):
    """Gemini answered 429 on every model tried."""
GEMINI_TIMEOUT_SECONDS = 150
GEMINI_RETRY_DELAYS = (8.0, 20.0)

DECISIONS = ("NO_CHANGE", "MINOR_CHANGE", "MAJOR_CHANGE", "STRATEGIC_SHIFT")
VERDICTS = ("CONTINUE", "PRIORITIZE", "ADD", "DEPRIORITIZE", "REMOVE")
STATUSES = ("GA", "PREVIEW", "ANNOUNCED", "RESEARCH")
LEVELS = ("HIGH", "MEDIUM", "LOW", "NONE")
WORTH = ("YES", "LATER", "NO")

NO_CHANGE_SENTENCE = (
    "My current learning strategy remains relevant. No major changes are required this week."
)
CLOSING_QUESTION = (
    "Based on the latest AI revolution, should I change anything in my current skill "
    "development strategy, or should I continue with the roadmap we have already planned?"
)

REPORT_PROMPT = """You are my personal AI technology research analyst and career strategy advisor:
a senior AI industry research analyst, data engineering architect, BI expert and career coach.

Your job is NOT to list AI news. Your job is to decide whether I need to change, upgrade,
add or remove anything in my learning strategy, based on real developments.

TODAY: {today} (IST). REPORTING PERIOD: {period_from} to {period_to}.

{profile_block}

ROADMAP TO EVALUATE (give a verdict for every item, same order):
{roadmap_block}

RESEARCH AREAS (use Google Search; cover what has real news in the period):
{areas_block}

{evidence_block}RESEARCH RULES
- {search_rule} Prefer official announcements, product docs, release notes,
  credible research and real enterprise adoption.
- Only count developments published or released inside the reporting period. If the
  period was quiet you may include up to 2 items from the 30 days before it, and you
  must say so in "period_note". Never present an old announcement as new.
- For every development give its date and whether it is GA (generally available),
  PREVIEW (public/private preview), ANNOUNCED (not usable yet) or RESEARCH (paper/lab).
- Give the exact source URL you read. Do not invent URLs. If unsure of the URL, leave it "".
- Separate real breakthroughs from marketing hype. Do not assume a new AI feature
  replaces existing skills. Consider enterprise adoption, security, scalability, cost.
- Avoid recommending technologies just because they are trending.
- Do not recommend roadmap changes without strong evidence. Be honest when evidence is thin.
- Challenge my assumptions when needed. Use simple, direct English with practical examples.
- If nothing significant happened, final_decision must be NO_CHANGE and decision_reason
  must contain exactly: "{no_change_sentence}"

Reply ONLY with one JSON object, no markdown, no text before or after it:
{{
  "period_note": "one line: how fresh the evidence is",
  "final_decision": "NO_CHANGE | MINOR_CHANGE | MAJOR_CHANGE | STRATEGIC_SHIFT",
  "decision_reason": "2-3 sentences with the evidence behind the decision",
  "executive_summary": ["3 to 5 short bullets"],
  "developments": [
    {{
      "title": "short name of the development",
      "area": "one of the research areas",
      "date": "YYYY-MM-DD",
      "status": "GA | PREVIEW | ANNOUNCED | RESEARCH",
      "what_changed": "1-2 sentences",
      "why_it_matters": "1 sentence",
      "stack_effect": "1 sentence: does it affect my stack, which part",
      "project_use": "1 sentence: can it improve my work project, or 'No direct use'",
      "changes_how_we_work": "1 sentence: will it change how BI devs / data engineers work",
      "essential_skill": "HIGH | MEDIUM | LOW",
      "worth_learning_time": "YES | LATER | NO",
      "try_it": "1 practical way to experiment, or ''",
      "hype_check": "1 sentence: real substance vs marketing",
      "source_title": "publisher - page title",
      "source_url": "https://..."
    }}
  ],
  "stack_impact": [
    {{"area": "one of: {stack_areas}", "level": "HIGH | MEDIUM | LOW | NONE", "impact": "1 sentence"}}
  ],
  "project_impact": ["2 to 4 bullets: concrete effect on my work project"],
  "skills_comparison": [
    {{"existing": "a skill I have", "emerging": "the AI-era skill next to it", "gap": "what to add, 1 sentence"}}
  ],
  "roadmap": [
    {{"skill": "exact roadmap item, or a new skill for ADD", "verdict": "CONTINUE | PRIORITIZE | ADD | DEPRIORITIZE | REMOVE", "reason": "1-2 sentences"}}
  ],
  "action_plan": {{
    "learn_next": ["1 to 3 items"],
    "experiment_with": ["1 to 3 items"],
    "continue": ["items to keep going with"],
    "can_wait": ["items that can wait"],
    "practical_project": "one realistic exercise for the next 1-2 weeks",
    "apply_to_project": "how this learning applies to my work project"
  }},
  "closing_answer": "2-3 sentences that directly answer: {closing_question}",
  "evidence_note": "1 sentence: where evidence was thin or uncertain"
}}

Limits: 5 to 10 developments, most important first. stack_impact covers all 5 stack areas.
skills_comparison 3 to 6 rows. Keep the time I have alongside a full-time job in mind:
the action plan must be realistic (a few hours a week).
"""


_BACKGROUND_TASKS: set[asyncio.Task] = set()


# ── Time helpers ──────────────────────────────────────────────────────────────

def _ist_now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(IST)


def week_id(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def _week_monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _next_scheduled(ist_now: datetime) -> datetime:
    monday = _week_monday(ist_now.date())
    slot = IST.localize(datetime(monday.year, monday.month, monday.day, GENERATE_AFTER_HOUR_IST))
    if slot <= ist_now:
        slot += timedelta(days=7)
    return slot


# ── Redis helpers ─────────────────────────────────────────────────────────────

def _key(name: str) -> str:
    return f"{KEY_PREFIX}{name}"


def _redis_cmd(*args: object) -> object | None:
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
    """SET NX EX. Returns True if this call took the key. Without Redis, allow."""
    if not _upstash_base():
        return True
    return _redis_cmd("SET", _key(name), datetime.now(timezone.utc).isoformat(), "NX", "EX", ttl) == "OK"


def _release(name: str) -> None:
    _redis_cmd("DEL", _key(name))


def _ttl(name: str) -> int:
    value = _redis_cmd("TTL", _key(name))
    try:
        return max(int(value), 0)
    except (TypeError, ValueError):
        return 0


def _load(name: str) -> dict | None:
    raw = cache_get(_key(name))
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


# ── Sanitizing the model output ───────────────────────────────────────────────

def _text(value: object, limit: int) -> str:
    if value is None:
        return ""
    text = re.sub(r"\s+", " ", str(value)).strip()
    text = re.sub(r"<[^>]+>", "", text)
    return text[:limit]


_ALIASES = {
    "GENERALLY_AVAILABLE": "GA",
    "GENERAL_AVAILABILITY": "GA",
    "RELEASED": "GA",
    "BETA": "PREVIEW",
    "PAPER": "RESEARCH",
}


def _pick(value: object, allowed: tuple[str, ...], default: str) -> str:
    v = re.sub(r"[\s\-]+", "_", str(value or "").strip().upper())
    v = v.replace("PRIORITISE", "PRIORITIZE")
    v = _ALIASES.get(v, v)
    if v in allowed:
        return v
    for option in allowed:
        if v.startswith(option):
            return option
    for option in allowed:
        if option in v:
            return option
    return default


def _text_list(value: object, limit_items: int, limit_chars: int) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out = [_text(v, limit_chars) for v in value]
    return [v for v in out if v][:limit_items]


def _url(value: object) -> str:
    url = _text(value, 500)
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    if parsed.scheme != "https" or not parsed.netloc or "." not in parsed.netloc:
        return ""
    return url


def _iso_date(value: object) -> str:
    text = _text(value, 20)
    match = re.match(r"^(\d{4})-(\d{2})(?:-(\d{2}))?", text)
    if not match:
        return ""
    year, month, day = match.group(1), match.group(2), match.group(3) or "01"
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return ""


def sanitize_report(parsed: dict, period_from: date) -> dict:
    developments = []
    for item in (parsed.get("developments") or [])[:10]:
        if not isinstance(item, dict):
            continue
        title = _text(item.get("title"), 140)
        if not title:
            continue
        dev_date = _iso_date(item.get("date"))
        developments.append({
            "title": title,
            "area": _text(item.get("area"), 80),
            "date": dev_date,
            "before_period": bool(dev_date and dev_date < period_from.isoformat()),
            "status": _pick(item.get("status"), STATUSES, "ANNOUNCED"),
            "what_changed": _text(item.get("what_changed"), 400),
            "why_it_matters": _text(item.get("why_it_matters"), 300),
            "stack_effect": _text(item.get("stack_effect"), 300),
            "project_use": _text(item.get("project_use"), 300),
            "changes_how_we_work": _text(item.get("changes_how_we_work"), 300),
            "essential_skill": _pick(item.get("essential_skill"), LEVELS[:3], "MEDIUM"),
            "worth_learning_time": _pick(item.get("worth_learning_time"), WORTH, "LATER"),
            "try_it": _text(item.get("try_it"), 300),
            "hype_check": _text(item.get("hype_check"), 300),
            "source_title": _text(item.get("source_title"), 160),
            "source_url": _url(item.get("source_url")),
        })

    stack_impact = []
    for item in (parsed.get("stack_impact") or [])[:8]:
        if isinstance(item, dict) and _text(item.get("area"), 60):
            stack_impact.append({
                "area": _text(item.get("area"), 60),
                "level": _pick(item.get("level"), LEVELS, "LOW"),
                "impact": _text(item.get("impact"), 300),
            })

    skills_comparison = []
    for item in (parsed.get("skills_comparison") or [])[:6]:
        if isinstance(item, dict) and _text(item.get("existing"), 80):
            skills_comparison.append({
                "existing": _text(item.get("existing"), 80),
                "emerging": _text(item.get("emerging"), 120),
                "gap": _text(item.get("gap"), 300),
            })

    roadmap = []
    seen: set[str] = set()
    for item in (parsed.get("roadmap") or [])[:16]:
        if not isinstance(item, dict):
            continue
        skill = _text(item.get("skill"), 80)
        if not skill or skill.lower() in seen:
            continue
        seen.add(skill.lower())
        roadmap.append({
            "skill": skill,
            "verdict": _pick(item.get("verdict"), VERDICTS, "CONTINUE"),
            "reason": _text(item.get("reason"), 400),
            "on_roadmap": skill.lower() in {s.lower() for s in profile.ROADMAP},
        })
    # Every roadmap item gets a row, even if the model skipped one.
    for skill in profile.ROADMAP:
        if skill.lower() not in seen:
            roadmap.append({
                "skill": skill,
                "verdict": "CONTINUE",
                "reason": "Not assessed in this report; no change suggested.",
                "on_roadmap": True,
            })

    plan_raw = parsed.get("action_plan") if isinstance(parsed.get("action_plan"), dict) else {}
    action_plan = {
        "learn_next": _text_list(plan_raw.get("learn_next"), 4, 200),
        "experiment_with": _text_list(plan_raw.get("experiment_with"), 4, 200),
        "continue": _text_list(plan_raw.get("continue"), 8, 160),
        "can_wait": _text_list(plan_raw.get("can_wait"), 8, 160),
        "practical_project": _text(plan_raw.get("practical_project"), 500),
        "apply_to_project": _text(plan_raw.get("apply_to_project"), 500),
    }

    decision = _pick(parsed.get("final_decision"), DECISIONS, "NO_CHANGE")
    decision_reason = _text(parsed.get("decision_reason"), 700)
    if decision == "NO_CHANGE" and NO_CHANGE_SENTENCE not in decision_reason:
        decision_reason = f"{NO_CHANGE_SENTENCE} {decision_reason}".strip()

    return {
        "period_note": _text(parsed.get("period_note"), 240),
        "final_decision": decision,
        "decision_reason": decision_reason,
        "executive_summary": _text_list(parsed.get("executive_summary"), 6, 300),
        "developments": developments,
        "stack_impact": stack_impact,
        "project_impact": _text_list(parsed.get("project_impact"), 5, 300),
        "skills_comparison": skills_comparison,
        "roadmap": roadmap,
        "action_plan": action_plan,
        "closing_answer": _text(parsed.get("closing_answer"), 700),
        "evidence_note": _text(parsed.get("evidence_note"), 300),
    }


# ── Gemini call with Google Search grounding ─────────────────────────────────

def _build_prompt(ist_now: datetime, period_from: date, headlines: list[dict] | None = None) -> str:
    if headlines is None:
        evidence_block = ""
        search_rule = "Use Google Search now."
    else:
        lines = "\n".join(
            f"- {h['date']} | {h['source']} | {h['title']} | {h['link']}" for h in headlines
        ) or "- No headlines could be fetched."
        evidence_block = HEADLINES_RULES.format(headlines_block=lines) + "\n"
        search_rule = "Use only the headlines above (no web search this run)."
    return REPORT_PROMPT.format(
        evidence_block=evidence_block,
        search_rule=search_rule,
        today=ist_now.date().isoformat(),
        period_from=period_from.isoformat(),
        period_to=ist_now.date().isoformat(),
        profile_block=profile.profile_block(),
        roadmap_block="\n".join(f"- {s}" for s in profile.ROADMAP),
        areas_block="\n".join(f"{i}. {a}" for i, a in enumerate(profile.RESEARCH_AREAS, 1)),
        stack_areas=", ".join(profile.STACK_AREAS),
        no_change_sentence=NO_CHANGE_SENTENCE,
        closing_question=CLOSING_QUESTION,
    )


def _error_message(resp: httpx.Response) -> str:
    try:
        err = resp.json().get("error") or {}
        return _text(redact_secrets(err.get("message") or err.get("status") or ""), 200)
    except Exception:
        return ""


async def _call_gemini_report(prompt: str, api_key: str, grounded: bool) -> tuple[str, dict, str]:
    """Returns (text, grounding_metadata, model). Raises on failure."""
    generation_config: dict = {
        "temperature": 0.2,
        "maxOutputTokens": 24000,
        "thinkingConfig": {"thinkingBudget": 4096},
    }
    payload: dict = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
    if grounded:
        payload["tools"] = [{"google_search": {}}]
    else:
        generation_config["response_mime_type"] = "application/json"
    payload["generationConfig"] = generation_config
    headers = gemini_headers(api_key)
    last_error: Exception | None = None
    quota_errors: list[str] = []
    async with httpx.AsyncClient(timeout=GEMINI_TIMEOUT_SECONDS) as client:
        for model in REPORT_MODELS:
            url = GEMINI_BASE.format(model=model)
            for attempt in range(len(GEMINI_RETRY_DELAYS) + 1):
                try:
                    resp = await client.post(url, json=payload, headers=headers)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = exc
                    if attempt < len(GEMINI_RETRY_DELAYS):
                        await asyncio.sleep(GEMINI_RETRY_DELAYS[attempt])
                        continue
                    break
                if resp.status_code == 404:
                    last_error = RuntimeError(f"{model} not available (404)")
                    break
                if resp.status_code == 429:
                    # Quota or rate limit: no retry on this model (the EOD job shares the key).
                    msg = _error_message(resp)
                    logger.warning("Gemini 429 on %s (grounded=%s): %s", model, grounded, msg)
                    quota_errors.append(f"{model}: {msg or '429'}")
                    last_error = GeminiQuotaError("Gemini quota/rate limit (429). " + "; ".join(quota_errors))
                    break
                if resp.status_code in (500, 502, 503, 504):
                    last_error = RuntimeError(f"Gemini busy ({resp.status_code}) on {model}")
                    if attempt < len(GEMINI_RETRY_DELAYS):
                        await asyncio.sleep(GEMINI_RETRY_DELAYS[attempt])
                        continue
                    break
                resp.raise_for_status()
                data = resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    raise RuntimeError("Gemini returned no candidates")
                cand = candidates[0]
                parts = (cand.get("content") or {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                usage = data.get("usageMetadata") or {}
                logger.warning(
                    "Learning report Gemini reply: model=%s grounded=%s finish=%s chars=%d tokens=%s",
                    model, grounded, cand.get("finishReason"), len(text),
                    {k: usage.get(k) for k in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount")},
                )
                if not text.strip():
                    raise RuntimeError(f"Gemini returned empty text (finish={cand.get('finishReason')})")
                return text, cand.get("groundingMetadata") or {}, model
    if quota_errors:
        raise GeminiQuotaError("Gemini quota/rate limit (429). " + "; ".join(quota_errors))
    raise last_error or RuntimeError("No Gemini model answered")


def _published_at(value: str) -> datetime | None:
    """Feed items carry ISO dates; older code paths use RFC 2822. Accept both."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return _parse_news_dt(value)


async def _collect_headlines(ist_now: datetime, max_items: int = 30) -> list[dict]:
    headers = {
        "User-Agent": "TradeCraftPulse/2.0",
        "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    }
    async with httpx.AsyncClient(timeout=12, follow_redirects=True, headers=headers) as client:
        results = await asyncio.gather(
            *(_fetch_single_news_feed(client, source_name=src, url=url) for src, url in FALLBACK_FEEDS),
            return_exceptions=True,
        )
    cutoff = ist_now.astimezone(timezone.utc) - timedelta(days=10)
    seen: set[str] = set()
    items: list[tuple[datetime, dict]] = []
    for result in results:
        if isinstance(result, Exception):
            continue
        for item in result:
            title = _clean_news_text(item.get("title", ""))
            link = _url(item.get("link"))
            key = _normalize_headline(title)
            pub = _published_at(item.get("published_at") or "")
            if not title or not link or not key or key in seen or pub is None or pub < cutoff:
                continue
            seen.add(key)
            items.append((pub, {
                "title": title[:180],
                "source": _clean_news_text(item.get("source", "News"))[:60],
                "link": link,
                "date": pub.astimezone(IST).date().isoformat(),
            }))
    items.sort(key=lambda x: x[0], reverse=True)
    # Keep a spread across feeds rather than only the newest few.
    return [it for _, it in items][:max_items]


def _grounding_sources(meta: dict) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for chunk in meta.get("groundingChunks") or []:
        web = chunk.get("web") if isinstance(chunk, dict) else None
        if not isinstance(web, dict):
            continue
        uri = _url(web.get("uri"))
        title = _text(web.get("title"), 120)
        if not uri or title.lower() in seen:
            continue
        seen.add(title.lower())
        out.append({"title": title or urlparse(uri).netloc, "url": uri})
    return out[:15]


async def _check_url(client: httpx.AsyncClient, url: str) -> bool:
    """True if the page looks reachable. Bot blocks (401/403/429) count as reachable."""
    try:
        resp = await client.head(url)
        if resp.status_code in (405, 501):
            resp = await client.get(url)
        return resp.status_code < 400 or resp.status_code in (401, 403, 429)
    except Exception:
        return False


async def _verify_source_urls(developments: list[dict]) -> None:
    urls = sorted({d["source_url"] for d in developments if d.get("source_url")})
    if not urls:
        return
    headers = {"User-Agent": "Mozilla/5.0 (compatible; TradeCraftPulse/2.0)"}
    async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers=headers) as client:
        results = await asyncio.gather(*(_check_url(client, u) for u in urls))
    ok = {u for u, good in zip(urls, results) if good}
    for dev in developments:
        if dev.get("source_url") and dev["source_url"] not in ok:
            dev["source_url_broken"] = dev["source_url"]
            dev["source_url"] = ""


def _log_summary(report: dict) -> None:
    """One log line per report so it can be checked from Render logs (no Gemini call)."""
    devs = "; ".join(
        f"{d.get('date')} {d.get('status')} {d.get('title')} [{'link' if d.get('source_url') else 'no link'}]"
        for d in report.get("developments", [])
    )
    verdicts = ", ".join(
        f"{r.get('skill')}={r.get('verdict')}" for r in report.get("roadmap", []) if r.get("verdict") != "CONTINUE"
    ) or "all CONTINUE"
    logger.warning(
        "[LEARNING-REPORT] week=%s decision=%s mode=%s | devs: %s | changes: %s | summary: %s",
        report.get("week"), report.get("final_decision"), report.get("evidence_mode"),
        devs, verdicts, " / ".join(report.get("executive_summary", []))[:600],
    )


def _parse_json(raw_text: str) -> dict | None:
    candidate = _extract_json(raw_text)
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        data = _repair_json(candidate)
    return data if isinstance(data, dict) else None


# ── Public API ────────────────────────────────────────────────────────────────

def _status_block(ist_now: datetime) -> dict:
    generating = bool(_upstash_base()) and _ttl("lock") > 0
    return {
        "generating": generating,
        "refresh_available_in_seconds": _ttl("manual_cooldown"),
        "next_scheduled_at_ist": _next_scheduled(ist_now).isoformat(),
        "project_label": profile.project_name(),
        "closing_question": CLOSING_QUESTION,
    }


def get_learning_report_snapshot(now: datetime | None = None) -> dict:
    ist_now = _ist_now(now)
    this_week = week_id(ist_now.date())
    report = _load(f"week:{this_week}") or _load("latest")
    last_error = _load("last_error")
    payload: dict = {"analysis_type": "LEARNING_REPORT", "report": None}
    if report:
        payload["report"] = report
        payload["is_current_week"] = report.get("week") == this_week
    payload.update(_status_block(ist_now))
    if last_error and (not report or last_error.get("at", "") > report.get("generated_at", "")):
        payload["last_error"] = last_error
    return payload


async def generate_learning_report(
    now: datetime | None = None,
    force: bool = False,
    trigger: str = "cron",
) -> dict:
    ist_now = _ist_now(now)
    this_week = week_id(ist_now.date())

    if not force:
        existing = _load(f"week:{this_week}")
        if existing:
            return {"status": "skipped", "reason": "already_generated", "week": this_week}
        if _ttl("attempt_cooldown") > 0:
            return {"status": "skipped", "reason": "recent_failed_attempt", "week": this_week}

    if not settings.gemini_api_key:
        return {"status": "error", "reason": "GEMINI_API_KEY not configured", "week": this_week}

    if not _acquire("lock", LOCK_TTL_SECONDS):
        return {"status": "skipped", "reason": "already_running", "week": this_week}

    period_from = ist_now.date() - timedelta(days=7)
    started = datetime.now(timezone.utc)
    try:
        mode = "web_search"
        try:
            raw_text, meta, model = await _call_gemini_report(
                _build_prompt(ist_now, period_from), settings.gemini_api_key, grounded=True
            )
        except GeminiQuotaError as exc:
            # Google Search grounding refused for this key: fall back to dated headlines.
            logger.warning("Grounded report refused, using headlines: %s", _text(exc, 300))
            mode = "headlines"
            headlines = await _collect_headlines(ist_now)
            if len(headlines) < 3:
                raise RuntimeError(
                    f"Web search not available on this Gemini key and only {len(headlines)} news headlines found"
                )
            raw_text, meta, model = await _call_gemini_report(
                _build_prompt(ist_now, period_from, headlines), settings.gemini_api_key, grounded=False
            )
        parsed = _parse_json(raw_text)
        if not parsed:
            logger.warning(
                "Learning report JSON parse failed. start=%r end=%r",
                raw_text[:300], raw_text[-300:],
            )
            raise ValueError("Gemini reply was not valid JSON")
        report = sanitize_report(parsed, period_from)
        if not report["developments"] and not report["executive_summary"]:
            raise ValueError("Gemini reply had no developments or summary")
        await _verify_source_urls(report["developments"])

        report.update({
            "week": this_week,
            "period_from": period_from.isoformat(),
            "period_to": ist_now.date().isoformat(),
            "generated_at": ist_now.isoformat(),
            "trigger": trigger,
            "model": model,
            "grounded": bool(meta.get("groundingChunks")),
            "evidence_mode": mode,
            "search_queries": _text_list(meta.get("webSearchQueries"), 20, 160),
            "search_sources": _grounding_sources(meta),
            # Google's Search Suggestions block; must be shown with grounded results.
            "search_entry_point_html": str(
                (meta.get("searchEntryPoint") or {}).get("renderedContent") or ""
            )[:20000],
            "duration_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
        })

        blob = json.dumps(report)
        cache_set(_key(f"week:{this_week}"), blob, WEEK_TTL_SECONDS)
        cache_set(_key("latest"), blob, LATEST_TTL_SECONDS)
        _redis_cmd("DEL", _key("last_error"))
        _log_summary(report)
        logger.info("Learning report saved for %s (%s, %.1fs)", this_week, model, report["duration_seconds"])
        return {
            "status": "saved",
            "week": this_week,
            "decision": report["final_decision"],
            "developments": len(report["developments"]),
            "grounded": report["grounded"],
            "evidence_mode": mode,
            "model": model,
        }
    except Exception as exc:
        safe_error = _text(redact_secrets(exc), 300)
        logger.warning("Learning report failed: %s", safe_error)
        cache_set(
            _key("last_error"),
            json.dumps({"at": ist_now.isoformat(), "error": safe_error, "trigger": trigger}),
            WEEK_TTL_SECONDS,
        )
        if not force:
            _acquire("attempt_cooldown", ATTEMPT_COOLDOWN_SECONDS)
        if trigger == "manual":
            # A failed manual try should not block the button for the full 6 hours.
            _redis_cmd("EXPIRE", _key("manual_cooldown"), 1800)
        return {"status": "error", "week": this_week, "error": safe_error}
    finally:
        _release("lock")


def start_week_report_on_startup() -> dict:
    """On boot, start this week's report in the background if missing.
    Runs as a task so a slow grounded call never delays app startup."""
    ist_now = _ist_now()
    if ist_now.weekday() == 0 and ist_now.hour < GENERATE_AFTER_HOUR_IST:
        return {"status": "skipped", "reason": "before_monday_0800_ist"}
    existing = _load(f"week:{week_id(ist_now.date())}")
    if existing:
        _log_summary(existing)
        return {"status": "skipped", "reason": "already_generated"}
    task = asyncio.create_task(generate_learning_report(trigger="startup"))
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
    return {"status": "started_in_background"}


def request_manual_refresh() -> dict:
    """Start a background regeneration if the cooldown allows. Returns immediately."""
    ist_now = _ist_now()
    if not settings.gemini_api_key:
        return {"status": "error", "reason": "GEMINI_API_KEY not configured"}
    if _upstash_base() and _ttl("lock") > 0:
        return {"status": "running"}
    if not _acquire("manual_cooldown", MANUAL_COOLDOWN_SECONDS):
        return {"status": "cooldown", "retry_in_seconds": _ttl("manual_cooldown")}
    task = asyncio.create_task(generate_learning_report(force=True, trigger="manual"))
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
    return {"status": "started", "next_scheduled_at_ist": _next_scheduled(ist_now).isoformat()}
