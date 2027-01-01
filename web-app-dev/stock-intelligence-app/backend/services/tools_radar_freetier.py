"""
Official free-tier check for the tools this app runs on.

Once a day the radar reads each tool's own pricing and free-plan pages
(listed in tools_radar_profile.IN_USE_TOOLS), keeps only the lines that state
a limit or a rule (numbers plus words like free, hours, GB, requests, pause),
and compares them with the last saved copy in Upstash. A changed line is
recorded as an official change with the lines added and removed.

This is the main signal for the "Your tools" tab. News headlines are only a
second, unconfirmed signal. No AI is used here.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import logging
import re
from datetime import datetime, timedelta, timezone

import httpx

from services import tools_radar_profile as profile
from services.ai_decision import cache_get, cache_set

logger = logging.getLogger(__name__)

KEY_PREFIX = "tools_radar:freetier:v1:"
PAGE_TTL_SECONDS = 60 * 60 * 24 * 400       # keep the baseline for a year
SUMMARY_TTL_SECONDS = 60 * 60 * 24 * 14
CHANGES_TTL_SECONDS = 60 * 60 * 24 * 120
CHANGES_KEEP_DAYS = 60
MAX_LINES = 250

_UA = "Mozilla/5.0 (compatible; TradeCraftToolsRadar/1.0; free-tier check)"

RULE_WORDS = (
    "free", "hobby", "limit", "hour", "gb", "mb", "tb", "request", "command", "minute",
    "pause", "sleep", "inactiv", "idle", "quota", "rpm", "rpd", "tpm", "per day", "per month",
    "/month", "/mo", "token", "deploy", "function", "bandwidth", "storage", "database",
    "project", "seat", "credit", "invocation", "build", "egress", "row", "connection",
    "retention", "expire", "delete", "suspend", "usage", "included", "cpu", "ram", "memory",
)

# Lines that change every day and say nothing about the free tier.
NOISE = re.compile(
    r"(\bago\b|©|copyright|cookie|last updated|updated on|\b20\d\d-\d\d-\d\d\b|"
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2},? 20\d\d\b|"
    r"subscribe|newsletter|sign in|log in|status page)",
    re.IGNORECASE,
)


def _key(name: str) -> str:
    return f"{KEY_PREFIX}{name}"


def _load(name: str):
    raw = cache_get(_key(name))
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _save(name: str, value, ttl: int) -> None:
    cache_set(_key(name), json.dumps(value), ttl)


def page_rules(page_html: str) -> list[str]:
    """Visible lines of a page that state a limit or rule (numbers + rule words)."""
    text = re.sub(r"(?is)<(script|style|noscript|svg|head|nav|footer)[^>]*>.*?</\1>", " ", page_html or "")
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|td|th|h[1-6]|section|article|dd|dt)>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    out: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not (12 <= len(line) <= 260):
            continue
        low = line.lower()
        if not re.search(r"\d", line) or not any(w in low for w in RULE_WORDS):
            continue
        if NOISE.search(line):
            continue
        if low in seen:
            continue
        seen.add(low)
        out.append(line)
        if len(out) >= MAX_LINES:
            break
    return out


def official_pages() -> list[tuple[str, str, str]]:
    """(tool_id, label, url) for every official page we check."""
    pages = []
    for t in profile.IN_USE_TOOLS:
        if t.get("docs_url"):
            pages.append((t["id"], "Free plan rules", t["docs_url"]))
        if t.get("pricing_url"):
            pages.append((t["id"], "Pricing", t["pricing_url"]))
    return pages


async def check_official_pages(now: datetime | None = None) -> dict:
    """Fetch every official page, compare with the saved copy, record changes.
    Returns {"summary": {...}, "new_changes": [...], "stats": {...}}."""
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    stamp = now_utc.isoformat()
    day = now_utc.date().isoformat()
    tools: dict[str, dict] = {t["id"]: {"id": t["id"], "pages": []} for t in profile.IN_USE_TOOLS}
    new_changes: list[dict] = []
    stats = {"pages": 0, "readable": 0, "baseline": 0, "changed": 0}
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": _UA, "Accept": "text/html"}) as client:
        for tool_id, label, url in official_pages():
            stats["pages"] += 1
            page_id = hashlib.sha1(url.encode()).hexdigest()[:12]
            entry = {"label": label, "url": url, "checked_at": stamp}
            try:
                resp = await client.get(url)
                lines = page_rules(resp.text) if resp.status_code == 200 else []
            except Exception:
                lines = []
            if len(lines) < 3:
                # The page could not be read (blocked, empty or built only by scripts).
                prev = _load(f"page:{page_id}") or {}
                entry.update({"status": "UNREADABLE", "since": prev.get("first_seen", "")})
                tools[tool_id]["pages"].append(entry)
                continue
            stats["readable"] += 1
            digest = hashlib.sha1("\n".join(lines).encode()).hexdigest()
            prev = _load(f"page:{page_id}")
            if not prev:
                _save(f"page:{page_id}", {"url": url, "lines": lines, "hash": digest, "first_seen": day, "changed_at": ""}, PAGE_TTL_SECONDS)
                stats["baseline"] += 1
                entry.update({"status": "BASELINE", "since": day, "rule_lines": len(lines)})
            elif prev.get("hash") == digest:
                entry.update({"status": "UNCHANGED", "since": prev.get("first_seen", ""), "changed_at": prev.get("changed_at", ""), "rule_lines": len(lines)})
            else:
                old = set(prev.get("lines") or [])
                cur = set(lines)
                added = [l for l in lines if l not in old][:8]
                removed = [l for l in (prev.get("lines") or []) if l not in cur][:8]
                _save(f"page:{page_id}", {"url": url, "lines": lines, "hash": digest, "first_seen": prev.get("first_seen", day), "changed_at": day}, PAGE_TTL_SECONDS)
                if added or removed:
                    stats["changed"] += 1
                    change = {"tool_id": tool_id, "label": label, "url": url, "date": day, "added": added, "removed": removed}
                    new_changes.append(change)
                    entry.update({"status": "CHANGED", "changed_at": day, "rule_lines": len(lines)})
                else:
                    entry.update({"status": "UNCHANGED", "since": prev.get("first_seen", ""), "rule_lines": len(lines)})
            tools[tool_id]["pages"].append(entry)

    changes = recent_changes()
    if new_changes:
        cutoff = (now_utc - timedelta(days=CHANGES_KEEP_DAYS)).date().isoformat()
        changes = [c for c in new_changes + changes if c.get("date", "") >= cutoff][:40]
        _save("changes", changes, CHANGES_TTL_SECONDS)
    summary = {"checked_at": stamp, "tools": list(tools.values()), "stats": stats}
    logger.warning(
        "[TOOLS-RADAR] official pages %s | %s",
        stats,
        "; ".join(f"{t['id']}: " + ", ".join(f"{p['label']}={p['status']}" for p in t["pages"]) for t in tools.values()),
    )
    _save("summary", summary, SUMMARY_TTL_SECONDS)
    return {"summary": summary, "new_changes": new_changes, "stats": stats}


def recent_changes(days: int | None = None, now: datetime | None = None) -> list[dict]:
    changes = _load("changes") or []
    if not isinstance(changes, list):
        return []
    if days is None:
        return changes
    cutoff = ((now or datetime.now(timezone.utc)) - timedelta(days=days)).date().isoformat()
    return [c for c in changes if c.get("date", "") >= cutoff]


def load_summary() -> dict | None:
    summary = _load("summary")
    return summary if isinstance(summary, dict) else None
