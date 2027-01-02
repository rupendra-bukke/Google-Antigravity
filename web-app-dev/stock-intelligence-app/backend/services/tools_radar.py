"""
Tools Radar: free tools, useful GitHub repos and free-tier changes for this stack.

Two outputs, both cached in Upstash Redis:

1. Latest finds (daily, no AI): new GitHub repos, Show HN launches and
   free-for.dev list changes, gathered from free public APIs.
2. Weekly edition (one Gemini call per ISO week, IST): picks 3-5 new tools,
   2-3 established free tools worth knowing, 4-6 GitHub repos, and the
   free-tier status of the tools this app runs on. Gemini may only pick from
   the candidates we collected, so every link and star count comes from the
   source itself, never from the model.

Page loads only read the cache. Collection runs from the daily scheduler, the
GitHub Actions cron endpoint, a startup backfill, or the rate-limited Refresh
button.

Data sources (all free, no keys needed):
- GitHub Search API (10 searches a minute without a token; optional
  TOOLS_RADAR_GITHUB_TOKEN raises it)
- Hacker News search by Algolia (Show HN launches, "free tier" stories)
- free-for.dev list (raw README + its last 14 days of commits)
- Google News RSS for each tool in use (free-tier and pricing news)
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import random
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, urlparse

import httpx
import pytz

from config import settings
from services import learning_profile
from services import tools_radar_freetier as freetier
from services import tools_radar_profile as profile
from services import tools_radar_user as user_state
from services.ai_decision import (
    _clean_news_text,
    _fetch_single_news_feed,
    _normalize_headline,
    _upstash_base,
    cache_get,
    cache_set,
    redact_secrets,
)
from services.learning_report import (
    GeminiQuotaError,
    _call_gemini_report,
    _parse_json,
    _published_at,
    _redis_cmd,
)

logger = logging.getLogger(__name__)

IST = pytz.timezone("Asia/Kolkata")

KEY_PREFIX = "tools_radar:v3:"
LEGACY_SHOWN_KEY = "tools_radar:v2:shown"   # carry the no-repeat history over from v2
EDITION_TTL_SECONDS = 60 * 60 * 24 * 21
LATEST_TTL_SECONDS = 60 * 60 * 24 * 60
FINDS_TTL_SECONDS = 60 * 60 * 24 * 3
SHOWN_TTL_SECONDS = 60 * 60 * 24 * 120
LOCK_TTL_SECONDS = 60 * 12
ATTEMPT_COOLDOWN_SECONDS = 60 * 60 * 3          # after a failed scheduled try
BUSY_COOLDOWN_SECONDS = 60 * 20                 # after Gemini was only busy (503)
BUSY_RETRY_WAIT_SECONDS = 45
MANUAL_COOLDOWN_SECONDS = 60 * 60 * 6
EDITION_AFTER_HOUR_IST = 8           # weekly edition from Monday 08:00 IST (the daily cron runs Pulse first, then this)
EDITION_SCHEMA = 4                   # bump when the edition gains sections; an older one is rebuilt once
NO_REPEAT_WEEKS = 8                  # an item shown in an edition is not picked again for 8 weeks

GITHUB_API = "https://api.github.com"
FFD_REPO = "ripienaar/free-for-dev"
FFD_RAW = "https://raw.githubusercontent.com/ripienaar/free-for-dev/master/README.md"
HN_SEARCH = "https://hn.algolia.com/api/v1/search"

FITS = ("HIGH", "MEDIUM", "LOW")
KINDS = ("FREE_TIER", "OPEN_SOURCE", "FREE_TRIAL", "PREVIEW", "UNKNOWN")
REPO_KINDS = ("LEARNING", "TEMPLATE", "TOOL", "AWESOME_LIST")
TOOL_STATUSES = ("OK", "WATCH", "CHANGED")

_BACKGROUND_TASKS: set[asyncio.Task] = set()

_UA = "TradeCraftToolsRadar/1.0 (+https://github.com)"


# ── Small helpers ─────────────────────────────────────────────────────────────

def _ist_now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(IST)


def week_id(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def _next_edition(ist_now: datetime) -> datetime:
    monday = ist_now.date() - timedelta(days=ist_now.weekday())
    slot = IST.localize(datetime(monday.year, monday.month, monday.day, EDITION_AFTER_HOUR_IST))
    if slot <= ist_now:
        slot += timedelta(days=7)
    return slot


def _key(name: str) -> str:
    return f"{KEY_PREFIX}{name}"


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
    except json.JSONDecodeError:
        return None


def _edition_current(week: str) -> bool:
    edition = _load(f"edition:{week}")
    return isinstance(edition, dict) and int(edition.get("schema") or 1) >= EDITION_SCHEMA


def _save(name: str, value, ttl: int) -> None:
    cache_set(_key(name), json.dumps(value), ttl)


def _text(value: object, limit: int) -> str:
    if value is None:
        return ""
    text = re.sub(r"<[^>]+>", "", str(value))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _url(value: object) -> str:
    url = _text(value, 500)
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    if parsed.scheme not in ("https", "http") or not parsed.netloc or "." not in parsed.netloc:
        return ""
    return url


def _pick(value: object, allowed: tuple[str, ...], default: str) -> str:
    v = re.sub(r"[\s\-]+", "_", str(value or "").strip().upper())
    if v in allowed:
        return v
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


def _norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def _days_ago(iso_value: str, today: date) -> int | None:
    try:
        d = datetime.fromisoformat(str(iso_value).replace("Z", "+00:00")).date()
    except ValueError:
        return None
    return (today - d).days


# ── Fit score ─────────────────────────────────────────────────────────────────

def _term_hits(text: str) -> list[str]:
    low = f" {text.lower()} "
    hits = []
    for term in profile.STACK_TERMS:
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", low):
            hits.append(term)
    return hits


def is_blocked(text: str) -> bool:
    low = text.lower()
    return any(b in low for b in profile.BLOCK_TERMS)


def fit_score(text: str, *, stars: int = 0, points: int = 0, age_days: int | None = None) -> int:
    """0-100: how well a candidate fits this stack (up to 60), plus how much attention
    it got (up to 20) and how new it is (up to 20), both scaled down when the fit is
    weak. Rule based, no AI."""
    if is_blocked(text):
        return 0
    hits = _term_hits(text)
    core = sum(profile.STACK_TERMS[t] for t in hits if t not in profile.GENERIC_TERMS)
    generic = min(profile.GENERIC_CAP, sum(profile.STACK_TERMS[t] for t in hits if t in profile.GENERIC_TERMS))
    stack = min(60, core + generic)
    popularity = 0.0
    if stars:
        popularity = max(popularity, min(20.0, math.log10(stars + 1) * 5))
    if points:
        popularity = max(popularity, min(20.0, points / 8))
    recency = 0
    if age_days is not None:
        recency = 20 if age_days <= 7 else 12 if age_days <= 14 else 6 if age_days <= 30 else 0
    # Attention and freshness only count in full for tools that fit the stack.
    relevance = min(1.0, stack / 20)
    return int(round(min(100, stack + (popularity + recency) * relevance)))


# ── Source 1: GitHub search ───────────────────────────────────────────────────

def _github_headers() -> dict:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": _UA, "X-GitHub-Api-Version": "2022-11-28"}
    token = (os.getenv("TOOLS_RADAR_GITHUB_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _repo_item(raw: dict, area: str, kind: str) -> dict | None:
    full_name = _text(raw.get("full_name"), 120)
    url = _url(raw.get("html_url"))
    if not full_name or not url or raw.get("archived") or raw.get("fork"):
        return None
    return {
        "full_name": full_name,
        "url": url,
        "description": _text(raw.get("description"), 300),
        "stars": int(raw.get("stargazers_count") or 0),
        "language": _text(raw.get("language"), 30),
        "topics": [_text(t, 30) for t in (raw.get("topics") or [])[:8]],
        "created_at": _text(raw.get("created_at"), 30),
        "pushed_at": _text(raw.get("pushed_at"), 30),
        "license": _text(((raw.get("license") or {}).get("spdx_id")), 30),
        "area": area,
        "search_kind": kind,
    }


async def _github_repos(client: httpx.AsyncClient, today: date, stats: dict) -> list[dict]:
    fill = {
        "d45": (today - timedelta(days=45)).isoformat(),
        "d60": (today - timedelta(days=60)).isoformat(),
        "d90": (today - timedelta(days=90)).isoformat(),
    }
    # Without a token the search API allows 10 calls a minute: space them out.
    gap = 2.5 if os.getenv("TOOLS_RADAR_GITHUB_TOKEN") else 6.5
    out: list[dict] = []
    seen: set[str] = set()
    for idx, spec in enumerate(profile.GITHUB_QUERIES):
        if idx:
            await asyncio.sleep(gap)
        q = spec["q"].format(**fill)
        try:
            resp = await client.get(
                f"{GITHUB_API}/search/repositories",
                params={"q": q, "sort": "stars", "order": "desc", "per_page": 8},
                headers=_github_headers(),
            )
        except Exception as exc:
            stats.setdefault("github_errors", []).append(_text(exc, 80))
            continue
        if resp.status_code != 200:
            stats.setdefault("github_errors", []).append(f"{resp.status_code} on query {idx + 1}")
            if resp.status_code in (403, 429):
                await asyncio.sleep(20)
            continue
        for raw in (resp.json().get("items") or [])[:8]:
            item = _repo_item(raw, spec["area"], spec["kind"])
            if item and item["full_name"].lower() not in seen:
                item["query"] = idx
                seen.add(item["full_name"].lower())
                out.append(item)
    stats["github_repos"] = len(out)
    return out


# ── Source 2: Hacker News (Algolia) ───────────────────────────────────────────

def _hn_relevant(title: str) -> bool:
    words = re.findall(r"[a-z0-9.+\-]+", title.lower())
    text = " " + " ".join(words) + " "
    return any(f" {w} " in text or (len(w) > 3 and w in text) for w in profile.RELEVANT_WORDS)


async def _hn_search(client: httpx.AsyncClient, params: dict) -> list[dict]:
    try:
        resp = await client.get(HN_SEARCH, params=params)
        if resp.status_code != 200:
            return []
        hits = resp.json().get("hits") or []
    except Exception:
        return []
    out = []
    for h in hits:
        title = _text(h.get("title"), 200)
        oid = _text(h.get("objectID"), 20)
        if not title or not oid:
            continue
        discussion = f"https://news.ycombinator.com/item?id={oid}"
        out.append({
            "hn_id": oid,
            "title": title,
            "url": _url(h.get("url")) or discussion,
            "discussion_url": discussion,
            "points": int(h.get("points") or 0),
            "comments": int(h.get("num_comments") or 0),
            "date": _text(h.get("created_at"), 10),
        })
    return out


async def _hn_launches(client: httpx.AsyncClient, now_utc: datetime, stats: dict) -> tuple[list[dict], list[dict]]:
    week_ago = int((now_utc - timedelta(days=10)).timestamp())
    two_weeks = int((now_utc - timedelta(days=14)).timestamp())
    show, free_news = await asyncio.gather(
        _hn_search(client, {
            "tags": "show_hn",
            "numericFilters": f"created_at_i>{week_ago},points>=12",
            "hitsPerPage": 200,
        }),
        _hn_search(client, {
            "query": "free tier",
            "tags": "story",
            "numericFilters": f"created_at_i>{two_weeks},points>=15",
            "hitsPerPage": 30,
        }),
    )
    show = [s for s in show if _hn_relevant(s["title"])]
    show.sort(key=lambda s: s["points"], reverse=True)
    stats["hn_show"] = len(show)
    stats["hn_free_tier"] = len(free_news)
    return show[:40], free_news[:20]


# ── Source 3: free-for.dev ────────────────────────────────────────────────────

_FFD_LINE = re.compile(r"^\s*[\*\-]\s+\[([^\]]+)\]\((https?://[^)\s]+)\)\s*[-–—:]*\s*(.*)$")


def parse_free_for_dev(markdown: str) -> list[dict]:
    entries: list[dict] = []
    section = ""
    for line in markdown.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        m = _FFD_LINE.match(line)
        if m and section:
            entries.append({
                "name": _text(m.group(1), 80),
                "url": _url(m.group(2)),
                "desc": _text(m.group(3), 400),
                "section": section,
            })
    return [e for e in entries if e["name"] and e["url"]]


def _patch_entries(patch: str, sign: str) -> list[dict]:
    out = []
    for line in (patch or "").splitlines():
        if line.startswith(sign) and not line.startswith(sign * 3):
            m = _FFD_LINE.match(line[1:])
            if m:
                out.append({"name": _text(m.group(1), 80), "url": _url(m.group(2)), "desc": _text(m.group(3), 400)})
    return out


async def _ffd_changes(client: httpx.AsyncClient, now_utc: datetime, stats: dict) -> dict:
    """Entries added, removed or edited in the free-for.dev list in the last 14 days."""
    since = (now_utc - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    added: dict[str, dict] = {}
    removed: dict[str, dict] = {}
    try:
        resp = await client.get(
            f"{GITHUB_API}/repos/{FFD_REPO}/commits",
            params={"path": "README.md", "since": since, "per_page": 15},
            headers=_github_headers(),
        )
        commits = resp.json() if resp.status_code == 200 else []
        if resp.status_code != 200:
            stats["ffd_commits_error"] = resp.status_code
    except Exception:
        commits = []
    if not isinstance(commits, list):
        commits = []
    for c in commits[:10]:
        sha = c.get("sha")
        day = _text(((c.get("commit") or {}).get("author") or {}).get("date"), 10)
        if not sha:
            continue
        try:
            detail = await client.get(f"{GITHUB_API}/repos/{FFD_REPO}/commits/{sha}", headers=_github_headers())
            if detail.status_code != 200:
                continue
            files = detail.json().get("files") or []
        except Exception:
            continue
        for f in files:
            if f.get("filename") != "README.md":
                continue
            for e in _patch_entries(f.get("patch") or "", "+"):
                added[_norm_name(e["name"])] = {**e, "date": day}
            for e in _patch_entries(f.get("patch") or "", "-"):
                removed.setdefault(_norm_name(e["name"]), {**e, "date": day})
    changed = []
    for key in list(added):
        if key in removed:
            old, new = removed.pop(key), added.pop(key)
            if old["desc"] != new["desc"]:
                changed.append({**new, "old_desc": old["desc"]})
    stats["ffd_commits"] = len(commits)
    stats["ffd_added"], stats["ffd_removed"], stats["ffd_changed"] = len(added), len(removed), len(changed)
    return {"added": list(added.values()), "removed": list(removed.values()), "changed": changed}


async def _ffd_catalog(client: httpx.AsyncClient, stats: dict) -> list[dict]:
    try:
        resp = await client.get(FFD_RAW)
        if resp.status_code != 200:
            return []
        entries = parse_free_for_dev(resp.text)
    except Exception:
        return []
    wanted = set(profile.CATALOG_SECTIONS)
    entries = [e for e in entries if e["section"] in wanted]
    stats["ffd_catalog"] = len(entries)
    return entries


# ── Source 4: news on the tools in use ────────────────────────────────────────

async def _tool_news(client: httpx.AsyncClient, now_utc: datetime, stats: dict) -> list[dict]:
    feeds = [
        (t["id"], "https://news.google.com/rss/search?q=" + quote(t["news_query"] + " when:14d") + "&hl=en-US&gl=US&ceid=US:en")
        for t in profile.IN_USE_TOOLS
    ]
    results = await asyncio.gather(
        *(_fetch_single_news_feed(client, source_name=tid, url=url) for tid, url in feeds),
        return_exceptions=True,
    )
    cutoff = now_utc - timedelta(days=15)
    out: list[dict] = []
    seen: set[str] = set()
    for (tid, _), result in zip(feeds, results):
        if isinstance(result, Exception):
            continue
        for item in result[:6]:
            title = _clean_news_text(item.get("title", ""))
            key = _normalize_headline(title)
            pub = _published_at(item.get("published_at") or "")
            link = _url(item.get("link"))
            if not title or not key or key in seen or not link or (pub and pub < cutoff):
                continue
            seen.add(key)
            out.append({
                "tool_id": tid,
                "title": title[:200],
                "url": link,
                "date": pub.astimezone(IST).date().isoformat() if pub else "",
            })
    stats["tool_news"] = len(out)
    return out


async def _launch_news(client: httpx.AsyncClient, now_utc: datetime, stats: dict) -> list[dict]:
    """Headlines about tools launched in the last week (Google News RSS)."""
    feeds = [
        (area, "https://news.google.com/rss/search?q=" + quote(q) + "&hl=en-US&gl=US&ceid=US:en")
        for area, q in profile.LAUNCH_NEWS_QUERIES
    ]
    results = await asyncio.gather(
        *(_fetch_single_news_feed(client, source_name=area, url=url) for area, url in feeds),
        return_exceptions=True,
    )
    cutoff = now_utc - timedelta(days=8)
    out: list[dict] = []
    seen: set[str] = set()
    for (area, _), result in zip(feeds, results):
        if isinstance(result, Exception):
            continue
        for item in result[:12]:
            title = _clean_news_text(item.get("title", ""))
            key = _normalize_headline(title)
            pub = _published_at(item.get("published_at") or "")
            link = _url(item.get("link"))
            if not title or not key or key in seen or not link or (pub and pub < cutoff):
                continue
            seen.add(key)
            out.append({
                "area": area,
                "title": title[:200],
                "source": _clean_news_text(item.get("source", "News"))[:60],
                "url": link,
                "date": pub.astimezone(IST).date().isoformat() if pub else "",
            })
    stats["launch_news"] = len(out)
    return out


async def _product_hunt(client: httpx.AsyncClient, now_utc: datetime, stats: dict) -> list[dict]:
    """New products from Product Hunt's public feed (optional)."""
    try:
        items = await _fetch_single_news_feed(client, source_name="Product Hunt", url=profile.PRODUCT_HUNT_FEED)
    except Exception:
        items = []
    cutoff = now_utc - timedelta(days=8)
    out = []
    for item in items[:60]:
        title = _clean_news_text(item.get("title", ""))
        link = _url(item.get("link"))
        pub = _published_at(item.get("published_at") or "")
        if not title or not link or (pub and pub < cutoff):
            continue
        out.append({
            "title": title[:160],
            "desc": _text(item.get("summary") or item.get("description") or "", 300),
            "url": link,
            "date": pub.astimezone(IST).date().isoformat() if pub else "",
        })
    stats["product_hunt"] = len(out)
    return out


async def _news_items(client: httpx.AsyncClient, query: str, source_name: str, now_utc: datetime, days: int, limit: int) -> list[dict]:
    url = "https://news.google.com/rss/search?q=" + quote(query) + "&hl=en-US&gl=US&ceid=US:en"
    try:
        items = await _fetch_single_news_feed(client, source_name=source_name, url=url)
    except Exception:
        return []
    cutoff = now_utc - timedelta(days=days)
    out = []
    for item in items[: limit * 2]:
        title = _clean_news_text(item.get("title", ""))
        link = _url(item.get("link"))
        pub = _published_at(item.get("published_at") or "")
        if not title or not link or (pub and pub < cutoff):
            continue
        out.append({
            "title": title[:200],
            "source": _clean_news_text(item.get("source", "News"))[:60],
            "url": link,
            "date": pub.astimezone(IST).date().isoformat() if pub else "",
        })
        if len(out) >= limit:
            break
    return out


async def _release_notes(client: httpx.AsyncClient, now_utc: datetime, stats: dict) -> list[dict]:
    """Recent releases and monthly update posts for the tools used at work."""
    out: list[dict] = []
    cutoff = (now_utc - timedelta(days=35)).date().isoformat()
    for src in profile.RELEASE_SOURCES:
        if src["kind"] == "github":
            try:
                resp = await client.get(f"{GITHUB_API}/repos/{src['repo']}/releases", params={"per_page": 8}, headers=_github_headers())
                releases = resp.json() if resp.status_code == 200 else []
            except Exception:
                releases = []
            if not isinstance(releases, list):
                releases = []
            kept = 0
            for r in releases:
                if r.get("draft") or r.get("prerelease"):
                    continue
                day = _text(r.get("published_at"), 10)
                if day and day < cutoff:
                    continue
                # Skip moving tags like "stable" or "latest"; keep real versions.
                title = _text(r.get("name"), 120)
                tag = _text(r.get("tag_name"), 60)
                if not re.search(r"\d+\.\d+", f"{title} {tag}"):
                    continue
                if not re.search(r"\d+\.\d+", title):
                    title = f"{src['name']} {tag}"
                elif src["name"].lower() not in title.lower():
                    title = f"{src['name']} {title}"
                body = _text(re.sub(r"[#*`>\[\]()_-]+", " ", r.get("body") or ""), 700)
                out.append({"tool_id": src["id"], "tool_name": src["name"], "title": title,
                            "url": _url(r.get("html_url")), "date": day, "detail": body, "source": "GitHub release"})
                kept += 1
                if kept >= 4:
                    break
        else:
            for n_ in await _news_items(client, src["query"], src["name"], now_utc, 35, 6):
                out.append({"tool_id": src["id"], "tool_name": src["name"], "title": n_["title"], "url": n_["url"],
                            "date": n_["date"], "detail": "", "source": f"News ({n_['source']})"})
    stats["release_notes"] = len(out)
    return out


async def _learning_news(client: httpx.AsyncClient, now_utc: datetime, stats: dict) -> list[dict]:
    results = await asyncio.gather(
        *(_news_items(client, q, "Learning", now_utc, 30, 10) for q in profile.LEARNING_NEWS_QUERIES),
        return_exceptions=True,
    )
    out, seen = [], set()
    for result in results:
        if isinstance(result, Exception):
            continue
        for item in result:
            key = _normalize_headline(item["title"])
            if key and key not in seen:
                seen.add(key)
                out.append(item)
    stats["learning_news"] = len(out)
    return out


async def _ai_api_news(client: httpx.AsyncClient, now_utc: datetime, stats: dict) -> list[dict]:
    out = await _news_items(client, profile.AI_API_NEWS_QUERY, "AI APIs", now_utc, 14, 10)
    stats["ai_api_news"] = len(out)
    return out


# ── Collection ────────────────────────────────────────────────────────────────

async def collect_sources(now: datetime | None = None) -> dict:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    today = now_utc.astimezone(IST).date()
    stats: dict = {}
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": _UA}) as client:
        (show, free_news), ffd_changes, catalog, news, launches, ph, releases, learning, ai_news = await asyncio.gather(
            _hn_launches(client, now_utc, stats),
            _ffd_changes(client, now_utc, stats),
            _ffd_catalog(client, stats),
            _tool_news(client, now_utc, stats),
            _launch_news(client, now_utc, stats),
            _product_hunt(client, now_utc, stats),
            _release_notes(client, now_utc, stats),
            _learning_news(client, now_utc, stats),
            _ai_api_news(client, now_utc, stats),
        )
        # GitHub search runs alone and spaced out (strict per-minute limit).
        repos = await _github_repos(client, today, stats)
    logger.warning("[TOOLS-RADAR] collected %s", stats)
    return {
        "collected_at": _ist_now(now).isoformat(),
        "repos": repos,
        "hn_show": show,
        "hn_free_tier": free_news,
        "ffd": ffd_changes,
        "catalog": catalog,
        "tool_news": news,
        "launch_news": launches,
        "product_hunt": ph,
        "release_notes": releases,
        "learning_news": learning,
        "ai_api_news": ai_news,
        "stats": stats,
    }


def _build_finds(src: dict, today: date) -> dict:
    """Latest finds: unreviewed, newest-first lists for the page (no AI)."""
    new_repos = [r for r in src["repos"] if r["search_kind"] == "new"]
    new_repos.sort(key=lambda r: r["stars"], reverse=True)
    return {
        "date": today.isoformat(),
        "collected_at": src["collected_at"],
        "repos": [
            {k: r[k] for k in ("full_name", "url", "description", "stars", "language", "created_at", "area")}
            for r in new_repos[:10]
        ],
        "new_tools": [
            {"name": c["name"][:120], "desc": c["desc"][:240], "url": c["url"], "source": c["source"],
             "date": c.get("date", ""), "fit_score": c["fit_score"], "discussion_url": c.get("discussion_url", "")}
            for c in _tool_pool(src, set(), today)[:12]
        ],
        "list_changes": (
            [{"change": "ADDED", **{k: e.get(k, "") for k in ("name", "url", "desc", "date")}} for e in src["ffd"]["added"][:8]]
            + [{"change": "CHANGED", **{k: e.get(k, "") for k in ("name", "url", "desc", "old_desc", "date")}} for e in src["ffd"]["changed"][:6]]
            + [{"change": "REMOVED", **{k: e.get(k, "") for k in ("name", "url", "desc", "date")}} for e in src["ffd"]["removed"][:6]]
        ),
        "stats": src["stats"],
    }


# ── Weekly edition (Gemini) ───────────────────────────────────────────────────

EDITION_PROMPT = """You are my tools scout. Each week you pick a few FREE tools and GitHub repos that
genuinely help me build, automate, learn or work, and you check the free tiers I already rely on.
Be selective and honest. Skip hype, paid-only products and anything with no real free option.

TODAY: {today} (IST).

ABOUT ME
{profile_block}

WHAT I WANT TOOLS FOR
{interests_block}

FREE TOOLS MY OWN WEB APP RUNS ON (ids in front)
{in_use_block}

CANDIDATES. You may ONLY pick from these lines, by id. Do not invent tools, repos, links,
star counts or prices. Lines marked NEW were launched, released or added to a free list
recently (Show HN, GitHub new repos, launch news, Product Hunt, free-for.dev). Lines marked
CATALOG are established tools from the free-for.dev list. "fit" is a 0-100 score from my
stack keywords, popularity and freshness: use it as a hint, not a rule.

NEW TOOLS (T ids):
{new_tools_block}

ESTABLISHED FREE TOOLS (C ids):
{catalog_block}

GITHUB REPOS (R ids; stars and dates are real):
{repos_block}

FREE-TIER EVIDENCE FOR MY TOOLS (N ids; official page changes, news headlines, list edits and HN stories):
{evidence_block}

RELEASES AND UPDATES OF THE TOOLS I USE AT WORK (U ids; last 5 weeks):
{updates_block}

FREE LEARNING OFFERS (L ids; news headlines from the last 30 days):
{learning_block}

FREE AI API TIERS (A ids; official page changes and headlines):
{ai_block}

WHAT I MARKED BEFORE (use it: more like what I saved or tried, less like what is not for me):
{marks_block}

RULES
- top_picks ("New this week"): up to 5 from T ids, best fit for me first. Do not miss a genuinely
  useful new free tool for automation (like n8n), data / BI (Power BI, Fabric, Databricks, Grafana,
  KQL), AI (agents, MCP, LLM APIs) or small web apps. Quality over count: only tools that clearly
  fit, with a real free tier or open source. 2 good picks beat 5 weak ones.
- A news headline line is about one product: name that product, and only pick it if the headline
  says it is free, has a free tier or is open source.
- stack_fit: which part of my work it fits, in a few words (for example "Power BI reports",
  "Databricks notebooks", "Grafana + KQL dashboards", "my web app's jobs", "automation").
- name: the product's own short name (1 to 4 words), not the launch post title.
- Never pick: tools whose main use is bypassing captchas, bot checks, paywalls or security;
  scraping personal data; trading or crypto bots; games; a blog post, study or demo with nothing
  I can use; anything unrelated to building, data, BI, automation, AI or learning.
- worth_knowing: 2 to 3 from C ids: established tools I may not know that fit my interests
  (prefer data, BI, automation, AI and hosting tools over niche APIs).
- repos: 4 to 6 from R ids: a mix of learning repos and new tools/templates. Prefer
  hands-on repos for Databricks, PySpark, Power BI, Microsoft Fabric, KQL / Azure Data Explorer,
  Grafana, n8n, AI agents. Include 1 CURATED LIST when one fits (kind AWESOME_LIST).
- free_tier: describe ONLY what the candidate line says. If the line does not say, write
  "Check the pricing page" and use kind UNKNOWN. Never guess limits.
- catch: the honest limit or risk (sleeps, row limits, card needed, preview, self-host only,
  young project, small community). One short sentence.
- how_it_helps: specific to me (my stack, my web app, my learning plan). One or two sentences.
- how_to_start: 2 or 3 short concrete steps.
- your_tools: one row for EVERY id in "free tools my own web app runs on". N lines that start with
  OFFICIAL come from the tool's own pricing or free-plan page and are the strongest evidence:
  status CHANGED when such a line shows a free limit or rule got smaller, stricter or removed;
  WATCH when it changed in a way that may matter. News, list edits and HN stories alone can only
  give WATCH. Otherwise OK. In note, say in plain words what changed and what it means for my app.
  Put the N ids you used in evidence.
- tool_updates: for each of powerbi, databricks, grafana, n8n that has U lines, up to 3 items that
  matter for my work, most useful first. Skip minor bug-fix releases. Say what changed and why it
  matters to me in plain words. Use only what the U line says.
- learning_offers: up to 4 from L ids that are clearly a FREE way to learn: a free course, a free
  exam voucher, a skills challenge, a free edition or free training. 0 is fine: skip product news,
  blog posts and anything paid. title is the offer's own name. Give the deadline only if the line
  states it.
- ai_apis: 1-2 sentences on the state of free LLM API tiers this week, plus up to 3 A items that
  matter for an app that runs on the Gemini free tier. Lines starting OFFICIAL are confirmed; for
  news lines write "reports say", never state them as fact.
- Simple, direct English.

Reply ONLY with one JSON object:
{{
  "headline": "one sentence on this week's best finds",
  "top_picks": [
    {{"id": "T1", "name": "tool name", "area": "BUILD | DATA | AUTOMATION | AI | LEARNING",
      "kind": "FREE_TIER | OPEN_SOURCE | FREE_TRIAL | PREVIEW | UNKNOWN", "fit": "HIGH | MEDIUM",
      "what_it_does": "1 sentence", "free_tier": "1 sentence", "catch": "1 sentence",
      "how_it_helps": "1-2 sentences", "stack_fit": "a few words", "how_to_start": ["step", "step"]}}
  ],
  "worth_knowing": [ same fields as top_picks, with C ids ],
  "repos": [
    {{"id": "R1", "kind": "LEARNING | TEMPLATE | TOOL | AWESOME_LIST", "area": "BUILD | DATA | AUTOMATION | AI | LEARNING",
      "fit": "HIGH | MEDIUM", "why_useful": "1 sentence", "how_to_use": "1-2 sentences"}}
  ],
  "your_tools": [
    {{"tool_id": "render", "status": "OK | WATCH | CHANGED", "note": "1 sentence", "evidence": ["N2"]}}
  ],
  "tool_updates": [
    {{"tool": "powerbi | databricks | grafana | n8n", "items": [{{"id": "U1", "what": "1 sentence", "why_it_matters": "1 sentence"}}]}}
  ],
  "learning_offers": [
    {{"id": "L1", "title": "short name", "what": "1 sentence", "who": "who offers it", "deadline": "date if stated, else ''",
      "how_it_helps": "1 sentence", "first_step": "1 sentence"}}
  ],
  "ai_apis": {{"summary": "1-2 sentences", "items": [{{"id": "A1", "note": "1 sentence"}}]}},
  "skipped_note": "1 sentence: what you skipped and why (hype, no free tier, off-topic)"
}}
"""


def _shown_recent(shown: dict, this_week: str) -> set[str]:
    """Ids shown in an edition in the last NO_REPEAT_WEEKS weeks (not counting this week)."""
    out = set()
    for item_id, wk in (shown or {}).items():
        if wk == this_week:
            continue
        try:
            y, w = wk.split("-W")
            shown_monday = date.fromisocalendar(int(y), int(w), 1)
        except (ValueError, TypeError):
            continue
        if (date.today() - shown_monday).days <= NO_REPEAT_WEEKS * 7:
            out.add(item_id)
    return out


def _tool_pool(src: dict, shown: set[str], today: date) -> list[dict]:
    """Every new-tool candidate from every source, scored for fit, best first."""
    pool: list[dict] = []
    for s_ in src["hn_show"]:
        pool.append({"key": f"hn:{s_['hn_id']}", "source": "Show HN", "name": re.sub(r"^Show HN:\s*", "", s_["title"]),
                     "desc": s_["title"], "url": s_["url"], "discussion_url": s_["discussion_url"],
                     "date": s_["date"], "points": s_["points"]})
    for e in src["ffd"]["added"] + src["ffd"]["changed"]:
        pool.append({"key": f"tool:{_norm_name(e['name'])}", "source": "free-for.dev list", "name": e["name"],
                     "desc": e["desc"], "url": e["url"], "date": e.get("date", "")})
    for r in src["repos"]:
        if r["search_kind"] != "new":
            continue
        pool.append({"key": f"repo:{r['full_name'].lower()}", "source": "GitHub (new repo)", "name": r["full_name"].split("/")[-1],
                     "desc": f"{r['description']} Topics: {', '.join(r.get('topics') or [])}", "url": r["url"],
                     "repo_url": r["url"], "date": r["created_at"][:10], "stars": r["stars"]})
    for n_ in src.get("launch_news", []):
        pool.append({"key": f"news:{_normalize_headline(n_['title'])[:60]}", "source": f"News ({n_['source']})",
                     "name": n_["title"], "desc": n_["title"], "url": n_["url"], "date": n_["date"]})
    for p_ in src.get("product_hunt", []):
        pool.append({"key": f"tool:{_norm_name(p_['title'].split(' - ')[0])}", "source": "Product Hunt",
                     "name": p_["title"], "desc": f"{p_['title']} {p_['desc']}", "url": p_["url"], "date": p_["date"]})
    seen: set[str] = set()
    out = []
    for c in pool:
        if c["key"] in shown or c["key"] in seen:
            continue
        seen.add(c["key"])
        age = _days_ago(c["date"], today) if c.get("date") else None
        c["fit_score"] = fit_score(f"{c['name']} {c['desc']}", stars=c.get("stars", 0), points=c.get("points", 0), age_days=age)
        if c["fit_score"] >= 20:
            out.append(c)
    out.sort(key=lambda c: c["fit_score"], reverse=True)
    return out


def _candidates(src: dict, shown: set[str], today: date) -> dict:
    """Numbered candidate lists for the prompt. Keys like T3 map back to source data."""
    tools: dict[str, dict] = {f"T{i}": c for i, c in enumerate(_tool_pool(src, shown, today)[:40], 1)}

    catalog: dict[str, dict] = {}
    pool = [e for e in src["catalog"] if f"tool:{_norm_name(e['name'])}" not in shown]
    # Best fit first; a stable weekly shuffle breaks ties so a re-run in the same week sees the same list.
    rng = random.Random(week_id(today))
    rng.shuffle(pool)
    for e in pool:
        e["fit_score"] = fit_score(f"{e['name']} {e['desc']} {e['section']}")
    pool.sort(key=lambda e: e["fit_score"], reverse=True)
    for i, e in enumerate([e for e in pool if e["fit_score"] > 0][:60], 1):
        catalog[f"C{i}"] = {"key": f"tool:{_norm_name(e['name'])}", "source": "free-for.dev list",
                            "name": e["name"], "desc": e["desc"], "url": e["url"], "section": e["section"],
                            "fit_score": e["fit_score"]}

    repos: dict[str, dict] = {}
    # Round-robin across the searches so every area gets a few candidates.
    by_query: dict[int, list[dict]] = {}
    for r in src["repos"]:
        by_query.setdefault(r.get("query", 0), []).append(r)
    ranked: list[dict] = []
    for rank in range(max((len(v) for v in by_query.values()), default=0)):
        for q in sorted(by_query):
            if rank < len(by_query[q]):
                ranked.append(by_query[q][rank])
    i = 0
    for r in ranked:
        key = f"repo:{r['full_name'].lower()}"
        if key in shown:
            continue
        i += 1
        repos[f"R{i}"] = {**r, "key": key}
        if i >= 45:
            break

    evidence: dict[str, dict] = {}
    j = 0
    for c in src.get("official_changes", []):
        if c.get("group", "in_use") != "in_use":
            continue
        j += 1
        parts = []
        if c.get("added"):
            parts.append("now says: " + " | ".join(c["added"][:5]))
        if c.get("removed"):
            parts.append("no longer says: " + " | ".join(c["removed"][:5]))
        evidence[f"N{j}"] = {"kind": "official", "tool_id": c["tool_id"],
                             "title": f"OFFICIAL {c['label']} page changed: " + "; ".join(parts),
                             "url": c["url"], "date": c["date"], "added": c.get("added", []), "removed": c.get("removed", [])}
    for item in src["tool_news"]:
        j += 1
        evidence[f"N{j}"] = {"kind": "news", "tool_id": item["tool_id"], "title": item["title"],
                             "url": item["url"], "date": item["date"]}
    in_use_words = {t["id"]: t["keywords"] for t in profile.IN_USE_TOOLS}
    for e in src["ffd"]["changed"] + src["ffd"]["removed"]:
        low = f"{e['name']} {e.get('desc', '')}".lower()
        for tid, words in in_use_words.items():
            if any(w in low for w in words) or _norm_name(e["name"]) == tid:
                j += 1
                what = "edited" if e.get("old_desc") else "removed"
                text = f"free-for.dev {what} '{e['name']}': {e.get('desc', '')}"
                if e.get("old_desc"):
                    text += f" (was: {e['old_desc']})"
                evidence[f"N{j}"] = {"kind": "list", "tool_id": tid, "title": text[:400], "url": e["url"], "date": e.get("date", "")}
    for s in src["hn_free_tier"]:
        low = s["title"].lower()
        for tid, words in in_use_words.items():
            if any(w in low for w in words):
                j += 1
                evidence[f"N{j}"] = {"kind": "hn", "tool_id": tid, "title": s["title"], "url": s["discussion_url"], "date": s["date"]}
    updates = {f"U{i}": {**u, "key": f"upd:{u['tool_id']}:{_normalize_headline(u['title'])[:50]}"}
               for i, u in enumerate(src.get("release_notes", [])[:24], 1)}
    learning = {}
    offer_words = re.compile(r"\b(course|courses|training|voucher|vouchers|challenge|certification|certificate|"
                             r"free edition|bootcamp|workshop|learning path|academy|tutorial series|scholarship)\b", re.I)
    pool_l = []
    for l in src.get("learning_news", []):
        if re.search(r"\bfree\b", l["title"], re.I) and offer_words.search(l["title"]):
            pool_l.append({**l, "key": f"learn:{_normalize_headline(l['title'])[:60]}"})
    # Established free learning resources from the free-for.dev list, best fit first.
    edu = [e for e in src["catalog"] if e["section"] == "Education and Career Development"]
    edu.sort(key=lambda e: fit_score(f"{e['name']} {e['desc']}"), reverse=True)
    for e in edu[:12]:
        pool_l.append({"title": f"{e['name']}: {e['desc'][:160]}", "url": e["url"], "date": "",
                       "source": "free-for.dev list", "key": f"learn:{_norm_name(e['name'])}"})
    for l in pool_l:
        if l["key"] in shown or any(v["key"] == l["key"] for v in learning.values()):
            continue
        learning[f"L{len(learning) + 1}"] = l
        if len(learning) >= 20:
            break
    ai_items: dict[str, dict] = {}
    k = 0
    for c in src.get("official_changes_ai", []):
        k += 1
        ai_items[f"A{k}"] = {"kind": "official", "title": f"OFFICIAL {c.get('tool_name', c['tool_id'])} {c['label']} page changed: "
                             + "; ".join(filter(None, ["now says: " + " | ".join(c.get("added", [])[:4]) if c.get("added") else "",
                                                       "no longer says: " + " | ".join(c.get("removed", [])[:4]) if c.get("removed") else ""])),
                             "url": c["url"], "date": c["date"], "source": "Official page"}
    for n_ in src.get("ai_api_news", []):
        k += 1
        ai_items[f"A{k}"] = {"kind": "news", "title": n_["title"], "url": n_["url"], "date": n_["date"], "source": n_["source"]}
    return {"tools": tools, "catalog": catalog, "repos": repos, "evidence": evidence,
            "updates": updates, "learning": learning, "ai": ai_items}


def _build_prompt(cands: dict, ist_now: datetime) -> str:
    def tool_line(cid: str, t: dict) -> str:
        extra = f" | {t['points']} HN points" if t.get("points") else ""
        extra += f" | {t['stars']} stars" if t.get("stars") else ""
        return f"{cid} NEW | fit {t['fit_score']} | {t['source']} | {t.get('date', '')} | {t['name']} | {t['desc'][:260]}{extra}"

    new_tools = "\n".join(tool_line(k, v) for k, v in cands["tools"].items()) or "- none this week"
    catalog = "\n".join(
        f"{k} CATALOG | fit {v['fit_score']} | {v['section']} | {v['name']} | {v['desc'][:240]}" for k, v in cands["catalog"].items()
    ) or "- none"
    repos = "\n".join(
        f"{k} | {'CURATED LIST | ' if v.get('search_kind') == 'list' else ''}{v['full_name']} | {v['stars']} stars | {v.get('language') or '-'} | created {v['created_at'][:10]} "
        f"| {', '.join(v.get('topics') or [])[:90]} | {v['description'][:200]}"
        for k, v in cands["repos"].items()
    ) or "- none"
    evidence = "\n".join(
        f"{k} | {v['tool_id']} | {v['date']} | {v['title'][:300]}" for k, v in cands["evidence"].items()
    ) or "- No free-tier news found for these tools in the last 2 weeks."
    updates = "\n".join(
        f"{k} | {v['tool_id']} | {v['date']} | {v['source']} | {v['title'][:160]} | {v.get('detail', '')[:400]}"
        for k, v in cands.get("updates", {}).items()
    ) or "- none"
    learning = "\n".join(
        f"{k} | {v['date']} | {v['source']} | {v['title'][:200]}" for k, v in cands.get("learning", {}).items()
    ) or "- none"
    ai_block = "\n".join(
        f"{k} | {v['date']} | {v['source']} | {v['title'][:300]}" for k, v in cands.get("ai", {}).items()
    ) or "- none"
    marks = cands.get("marks") or {}
    liked = [m["name"] for m in marks.values() if m.get("status") in ("saved", "tried") and m.get("name")][:25]
    disliked = [m["name"] for m in marks.values() if m.get("status") == "dismissed" and m.get("name")][:25]
    marks_block = f"- Saved or tried: {', '.join(liked) or 'nothing yet'}\n- Not for me: {', '.join(disliked) or 'nothing yet'}"
    return EDITION_PROMPT.format(
        updates_block=updates,
        learning_block=learning,
        ai_block=ai_block,
        marks_block=marks_block,
        today=ist_now.date().isoformat(),
        profile_block=learning_profile.profile_block(),
        interests_block=profile.interests_block(),
        in_use_block=profile.in_use_block(),
        new_tools_block=new_tools,
        catalog_block=catalog,
        repos_block=repos,
        evidence_block=evidence,
    )


def _tool_card(item: dict, src: dict, today: date, is_new: bool) -> dict:
    age = _days_ago(src.get("date") or "", today) if src.get("date") else None
    return {
        "name": _text(item.get("name"), 80) or src["name"],
        "area": _pick(item.get("area"), tuple(profile.AREAS), "BUILD"),
        "kind": _pick(item.get("kind"), KINDS, "UNKNOWN"),
        "fit": _pick(item.get("fit"), FITS, "MEDIUM"),
        "what_it_does": _text(item.get("what_it_does"), 300),
        "free_tier": _text(item.get("free_tier"), 300) or "Check the pricing page",
        "catch": _text(item.get("catch"), 240),
        "how_it_helps": _text(item.get("how_it_helps"), 400),
        "how_to_start": _text_list(item.get("how_to_start"), 3, 160),
        "stack_fit": _text(item.get("stack_fit"), 200),
        "fit_score": int(src.get("fit_score") or 0),
        "repo_url": src.get("repo_url", ""),
        "url": src["url"],
        "discussion_url": src.get("discussion_url", ""),
        "source": src["source"],
        "source_date": src.get("date", ""),
        "hn_points": src.get("points"),
        "is_new_release": bool(is_new and age is not None and age <= 14),
        "key": src["key"],
    }


def sanitize_edition(parsed: dict, cands: dict, today: date) -> dict:
    used: set[str] = set()

    def picks(field: str, pool: dict, limit: int, is_new: bool) -> list[dict]:
        out = []
        for item in (parsed.get(field) or []):
            if not isinstance(item, dict):
                continue
            cid = _text(item.get("id"), 8).upper()
            src = pool.get(cid)
            if not src or src["key"] in used:
                continue
            used.add(src["key"])
            out.append(_tool_card(item, src, today, is_new))
            if len(out) >= limit:
                break
        return out

    top = picks("top_picks", cands["tools"], 5, True)
    top.sort(key=lambda c: c["fit_score"], reverse=True)
    worth = picks("worth_knowing", cands["catalog"], 3, False)

    repos = []
    for item in (parsed.get("repos") or []):
        if not isinstance(item, dict):
            continue
        src = cands["repos"].get(_text(item.get("id"), 8).upper())
        if not src or src["key"] in used:
            continue
        used.add(src["key"])
        age = _days_ago(src["created_at"], today)
        repos.append({
            "full_name": src["full_name"],
            "url": src["url"],
            "description": src["description"],
            "stars": src["stars"],
            "language": src["language"],
            "license": src["license"],
            "created_at": src["created_at"][:10],
            "pushed_at": src["pushed_at"][:10],
            "kind": _pick(item.get("kind"), REPO_KINDS, "TOOL"),
            "area": _pick(item.get("area"), tuple(profile.AREAS), src["area"]),
            "fit": _pick(item.get("fit"), FITS, "MEDIUM"),
            "why_useful": _text(item.get("why_useful"), 300),
            "how_to_use": _text(item.get("how_to_use"), 400),
            "is_new_release": bool(age is not None and age <= 30),
            "key": src["key"],
        })
        if len(repos) >= 6:
            break

    rows = {}
    for item in (parsed.get("your_tools") or []):
        if isinstance(item, dict):
            rows[_text(item.get("tool_id"), 20).lower()] = item
    your_tools = []
    for t in profile.IN_USE_TOOLS:
        item = rows.get(t["id"], {})
        evidence = []
        for eid in _text_list(item.get("evidence"), 4, 8):
            ev = cands["evidence"].get(eid.upper())
            if ev and ev["tool_id"] == t["id"]:
                evidence.append({k: ev.get(k) for k in ("title", "url", "date", "kind", "added", "removed") if ev.get(k) is not None})
        # An official page change always counts, even if the model skipped it.
        official = [ev for ev in cands["evidence"].values() if ev["tool_id"] == t["id"] and ev["kind"] == "official"]
        for ev in official:
            if not any(e.get("url") == ev["url"] and e.get("kind") == "official" for e in evidence):
                evidence.insert(0, {k: ev.get(k) for k in ("title", "url", "date", "kind", "added", "removed")})
        status = _pick(item.get("status"), TOOL_STATUSES, "OK")
        note = _text(item.get("note"), 300)
        if status != "OK" and not evidence:
            status, note = "OK", ""
        confirmed = bool(official)
        if confirmed and status == "OK":
            status = "WATCH"
            note = note or "The official free-plan page changed. Read the lines below."
        if status == "CHANGED" and not confirmed:
            status = "WATCH"   # headlines alone never count as a confirmed change
        your_tools.append({
            "id": t["id"],
            "status": status,
            "confirmed": confirmed,
            "note": note or "No change on the official pages, and no free-tier news.",
            "evidence": evidence,
        })

    tool_updates = []
    names = {s_["id"]: s_ for s_ in profile.RELEASE_SOURCES}
    for group in (parsed.get("tool_updates") or []):
        if not isinstance(group, dict):
            continue
        tool = _text(group.get("tool"), 20).lower()
        if tool not in names or any(t["tool"] == tool for t in tool_updates):
            continue
        items = []
        for it in (group.get("items") or [])[:3]:
            if not isinstance(it, dict):
                continue
            src = cands.get("updates", {}).get(_text(it.get("id"), 8).upper())
            if not src or src["tool_id"] != tool:
                continue
            items.append({"title": src["title"], "url": src["url"], "date": src["date"], "source": src["source"],
                          "what": _text(it.get("what"), 300), "why_it_matters": _text(it.get("why_it_matters"), 300), "key": src["key"]})
        if items:
            tool_updates.append({"tool": tool, "name": names[tool]["name"], "home_url": names[tool]["home_url"], "items": items})

    learning_offers = []
    for it in (parsed.get("learning_offers") or [])[:4]:
        if not isinstance(it, dict):
            continue
        src = cands.get("learning", {}).get(_text(it.get("id"), 8).upper())
        if not src or src["key"] in used:
            continue
        used.add(src["key"])
        learning_offers.append({
            "title": _text(it.get("title"), 120) or src["title"], "what": _text(it.get("what"), 300),
            "who": _text(it.get("who"), 80), "deadline": _text(it.get("deadline"), 40),
            "how_it_helps": _text(it.get("how_it_helps"), 300), "first_step": _text(it.get("first_step"), 240),
            "url": src["url"], "source": src["source"], "date": src["date"], "key": src["key"],
        })

    ai_raw = parsed.get("ai_apis") if isinstance(parsed.get("ai_apis"), dict) else {}
    ai_items = []
    for it in (ai_raw.get("items") or [])[:3]:
        if not isinstance(it, dict):
            continue
        src = cands.get("ai", {}).get(_text(it.get("id"), 8).upper())
        if src:
            ai_items.append({"title": src["title"][:300], "url": src["url"], "date": src["date"], "kind": src["kind"],
                             "source": src["source"], "note": _text(it.get("note"), 300)})
    ai_apis = {"summary": _text(ai_raw.get("summary"), 400), "items": ai_items}

    return {
        "headline": _text(parsed.get("headline"), 300),
        "tool_updates": tool_updates,
        "learning_offers": learning_offers,
        "ai_apis": ai_apis,
        "top_picks": top,
        "worth_knowing": worth,
        "repos": repos,
        "your_tools": your_tools,
        "skipped_note": _text(parsed.get("skipped_note"), 300),
    }


def _log_edition(edition: dict) -> None:
    detail = {
        "picks": [{k: p.get(k) for k in ("name", "free_tier", "catch", "how_it_helps")} for p in edition.get("top_picks", []) + edition.get("worth_knowing", [])],
        "repos": [{k: r.get(k) for k in ("full_name", "why_useful")} for r in edition.get("repos", [])],
        "tools": [{"id": t["id"], "status": t["status"], "note": t["note"], "evidence": [e["title"][:90] for e in t["evidence"]]} for t in edition.get("your_tools", []) if t["status"] != "OK"],
        "tool_updates": [{"tool": g["tool"], "items": [i["title"][:80] for i in g["items"]]} for g in edition.get("tool_updates", [])],
        "learning": [l["title"][:80] for l in edition.get("learning_offers", [])],
        "ai_apis": (edition.get("ai_apis") or {}).get("summary", "")[:200],
    }
    logger.warning("[TOOLS-RADAR] detail %s", json.dumps(detail)[:6000])
    logger.warning(
        "[TOOLS-RADAR] edition=%s picks=%s | worth=%s | repos=%s | tools=%s | headline=%s",
        edition.get("week"),
        "; ".join(f"{p['name']} ({p['area']},{p['kind']},{p['source']})" for p in edition.get("top_picks", [])),
        "; ".join(p["name"] for p in edition.get("worth_knowing", [])),
        "; ".join(f"{r['full_name']} {r['stars']}*" for r in edition.get("repos", [])),
        ", ".join(f"{t['id']}={t['status']}" for t in edition.get("your_tools", [])),
        edition.get("headline", "")[:200],
    )


async def _save_finds(src: dict, ist_now: datetime) -> dict:
    finds = _build_finds(src, ist_now.date())
    _save("finds:latest", finds, FINDS_TTL_SECONDS)
    _save(f"finds_done:{ist_now.date().isoformat()}", {"at": ist_now.isoformat()}, 60 * 60 * 30)
    return finds


async def run_tools_radar(now: datetime | None = None, force: bool = False, trigger: str = "cron") -> dict:
    """Daily job: refresh Latest finds, and build this week's edition if it is missing."""
    ist_now = _ist_now(now)
    this_week = week_id(ist_now.date())
    today_key = ist_now.date().isoformat()

    edition_due = force or (
        not _edition_current(this_week)
        and not (ist_now.weekday() == 0 and ist_now.hour < EDITION_AFTER_HOUR_IST)
        and _ttl("retry_after") == 0
    )
    finds_due = force or not _load(f"finds_done:{today_key}")
    if not edition_due and not finds_due:
        return {"status": "skipped", "reason": "up_to_date", "week": this_week}
    if edition_due and not settings.gemini_api_key:
        edition_due = False
        if not finds_due:
            return {"status": "error", "reason": "GEMINI_API_KEY not configured", "week": this_week}

    if not _acquire("lock", LOCK_TTL_SECONDS):
        return {"status": "skipped", "reason": "already_running", "week": this_week}

    started = datetime.now(timezone.utc)
    result: dict = {"week": this_week, "trigger": trigger}
    try:
        src = await collect_sources(now)
        try:
            official = await freetier.check_official_pages(now)
            src["stats"]["official_pages"] = official["stats"]
        except Exception as exc:  # never lose the rest of the run over this check
            logger.warning("Tools radar official page check failed: %s", _text(redact_secrets(exc), 200))
            src["stats"]["official_pages"] = {"error": _text(exc, 120)}
        recent = freetier.recent_changes(days=10, now=now)
        src["official_changes"] = [c for c in recent if c.get("group", "in_use") == "in_use"]
        src["official_changes_ai"] = [c for c in recent if c.get("group") == "ai_api"]
        finds = await _save_finds(src, ist_now)
        result["finds"] = {"repos": len(finds["repos"]), "new_tools": len(finds["new_tools"]), "list_changes": len(finds["list_changes"])}
        result["stats"] = src["stats"]
        if not edition_due:
            result["status"] = "finds_saved"
            return result

        shown = _load("shown")
        if shown is None:
            try:
                shown = json.loads(cache_get(LEGACY_SHOWN_KEY) or "{}")
            except json.JSONDecodeError:
                shown = {}
        marks = user_state.all_marks()
        skip = _shown_recent(shown, this_week) | {k for k, m in marks.items() if m.get("status") == "dismissed"}
        cands = _candidates(src, skip, ist_now.date())
        cands["marks"] = marks
        if len(cands["tools"]) + len(cands["catalog"]) < 3 or len(cands["repos"]) < 2:
            raise RuntimeError(f"Too few candidates (tools {len(cands['tools'])}, repos {len(cands['repos'])})")
        prompt = _build_prompt(cands, ist_now)
        try:
            raw_text, _meta, model = await _call_gemini_report(prompt, settings.gemini_api_key, grounded=False)
        except RuntimeError as exc:
            if "busy" not in str(exc).lower():
                raise
            # Gemini overloaded (503): wait once and try again before giving up.
            logger.warning("Tools radar: Gemini busy, retrying in %ss", BUSY_RETRY_WAIT_SECONDS)
            await asyncio.sleep(BUSY_RETRY_WAIT_SECONDS)
            raw_text, _meta, model = await _call_gemini_report(prompt, settings.gemini_api_key, grounded=False)
        parsed = _parse_json(raw_text)
        if not parsed:
            logger.warning("Tools radar JSON parse failed. start=%r end=%r", raw_text[:300], raw_text[-300:])
            raise ValueError("Gemini reply was not valid JSON")
        edition = sanitize_edition(parsed, cands, ist_now.date())
        if not edition["top_picks"] and not edition["worth_knowing"] and not edition["repos"]:
            raise ValueError("Gemini reply had no usable picks")

        previous = _load("latest") or {}
        edition.update({
            "schema": EDITION_SCHEMA,
            "week": this_week,
            "generated_at": ist_now.isoformat(),
            "trigger": trigger,
            "model": model,
            "previous_week": previous.get("week") if previous.get("week") != this_week else previous.get("previous_week"),
            "candidate_counts": {k: len(v) for k, v in cands.items()},
            "sources": src["stats"],
            "duration_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 1),
        })
        _save(f"edition:{this_week}", edition, EDITION_TTL_SECONDS)
        _save("latest", edition, LATEST_TTL_SECONDS)
        # Remember what was shown so the next weeks bring new items.
        for card in edition["top_picks"] + edition["worth_knowing"] + edition["repos"] + edition["learning_offers"]:
            shown[card["key"]] = this_week
        _save("shown", shown, SHOWN_TTL_SECONDS)
        _redis_cmd("DEL", _key("last_error"))
        _log_edition(edition)
        result.update({
            "status": "saved",
            "top_picks": len(edition["top_picks"]),
            "worth_knowing": len(edition["worth_knowing"]),
            "repos": len(edition["repos"]),
            "model": model,
        })
        return result
    except Exception as exc:
        safe_error = _text(redact_secrets(exc), 300)
        if isinstance(exc, GeminiQuotaError):
            safe_error = "Gemini free limit reached for now. " + safe_error
        logger.warning("Tools radar failed: %s", safe_error)
        _save("last_error", {"at": ist_now.isoformat(), "error": safe_error, "trigger": trigger}, EDITION_TTL_SECONDS)
        if not force:
            busy = "busy" in safe_error.lower()
            _acquire("retry_after", BUSY_COOLDOWN_SECONDS if busy else ATTEMPT_COOLDOWN_SECONDS)
        if trigger == "manual":
            _redis_cmd("EXPIRE", _key("manual_cooldown"), 1800)
        result.update({"status": "error", "error": safe_error})
        return result
    finally:
        _release("lock")


def _start_background(**kwargs) -> None:
    task = asyncio.create_task(run_tools_radar(**kwargs))
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


def start_on_startup() -> dict:
    """On boot, catch up on today's finds / this week's edition in the background."""
    ist_now = _ist_now()
    existing = _load(f"edition:{week_id(ist_now.date())}") if _edition_current(week_id(ist_now.date())) else None
    finds_done = _load(f"finds_done:{ist_now.date().isoformat()}")
    if existing and finds_done:
        _log_edition(existing)
        return {"status": "skipped", "reason": "up_to_date"}
    _start_background(trigger="startup")
    return {"status": "started_in_background"}


def start_from_cron(force: bool = False) -> dict:
    """GitHub Actions entry: returns at once, the work runs in the background."""
    if _upstash_base() and _ttl("lock") > 0:
        return {"status": "running"}
    _start_background(force=force, trigger="github-actions")
    return {"status": "started"}


def request_manual_refresh() -> dict:
    if not settings.gemini_api_key:
        return {"status": "error", "reason": "GEMINI_API_KEY not configured"}
    if _upstash_base() and _ttl("lock") > 0:
        return {"status": "running"}
    if not _acquire("manual_cooldown", MANUAL_COOLDOWN_SECONDS):
        return {"status": "cooldown", "retry_in_seconds": _ttl("manual_cooldown")}
    _start_background(force=True, trigger="manual")
    return {"status": "started"}


def get_tools_radar_snapshot(now: datetime | None = None, user_id: str = "") -> dict:
    ist_now = _ist_now(now)
    this_week = week_id(ist_now.date())
    edition = _load(f"edition:{this_week}") or _load("latest")
    if isinstance(edition, dict):
        # Older editions had no keys; give every card one so it can be saved or dismissed.
        for group in ("top_picks", "worth_knowing"):
            for card in edition.get(group, []):
                card.setdefault("key", f"tool:{_norm_name(card.get('name', ''))}")
        for card in edition.get("repos", []):
            card.setdefault("key", f"repo:{card.get('full_name', '').lower()}")
    last_error = _load("last_error")
    payload = {
        "analysis_type": "TOOLS_RADAR",
        "edition": edition if isinstance(edition, dict) else None,
        "is_current_week": isinstance(edition, dict) and edition.get("week") == this_week,
        "finds": _load("finds:latest"),
        "in_use": [{k: t[k] for k in ("id", "name", "use", "free_rule", "pricing_url", "docs_url")} for t in profile.IN_USE_TOOLS],
        "official_check": freetier.load_summary(),
        "official_changes": freetier.recent_changes(days=60, now=now),
        "ai_api_pages": [{k: a[k] for k in ("id", "name", "label", "url")} for a in profile.AI_API_PAGES],
        "marks": user_state.get_marks(user_id) if user_id else {},
        "watchlist": user_state.get_watchlist(user_id) if user_id else [],
        "watch_presets": profile.WATCH_PRESETS,
        "watch_max": profile.WATCH_MAX_PER_USER,
        "areas": profile.AREAS,
        "generating": bool(_upstash_base()) and _ttl("lock") > 0,
        "refresh_available_in_seconds": _ttl("manual_cooldown"),
        "next_edition_at_ist": _next_edition(ist_now).isoformat(),
    }
    if last_error and (not edition or last_error.get("at", "") > (edition or {}).get("generated_at", "")):
        payload["last_error"] = last_error
    return payload
