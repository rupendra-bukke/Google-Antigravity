"""
Per-user Tools Radar state: Save / Tried / Not for me marks and the user's own
watch list of free tools to check. Stored in Upstash, one small JSON value per
user. No AI here.

Watch list pages are fetched by the server every day, so every URL must be a
public https page (no private or local addresses), checked again on every
redirect.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import httpx

from services import tools_radar_profile as profile
from services.ai_decision import _upstash_base, cache_get, cache_set

KEY_PREFIX = "tools_radar:user:v1:"
TTL_SECONDS = 60 * 60 * 24 * 365
USERS_INDEX_TTL = 60 * 60 * 24 * 365
STATUSES = ("saved", "tried", "dismissed")
KINDS = ("tool", "repo", "learning", "update")
MAX_MARKS = 400


def _key(name: str) -> str:
    return f"{KEY_PREFIX}{name}"


def _safe_user(user_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", str(user_id or ""))[:64] or "anon"


def _load(name: str, default):
    raw = cache_get(_key(name))
    if not raw:
        return default
    try:
        value = json.loads(raw)
        return value if isinstance(value, type(default)) else default
    except json.JSONDecodeError:
        return default


def _save(name: str, value) -> None:
    cache_set(_key(name), json.dumps(value), TTL_SECONDS)


def _clean(value: object, limit: int) -> str:
    text = re.sub(r"<[^>]+>", "", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def _remember_user(user_id: str) -> None:
    users = _load("users", [])
    if user_id not in users:
        users.append(user_id)
        cache_set(_key("users"), json.dumps(users[-50:]), USERS_INDEX_TTL)


# ── Safe URLs ─────────────────────────────────────────────────────────────────

def _host_is_public(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError):
        return False
    if not infos:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if not ip.is_global:
            return False
    return True


def url_shape_ok(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host or "." not in host:
        return False
    if parsed.username or parsed.password or (parsed.port not in (None, 443)):
        return False
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        return False
    try:
        ipaddress.ip_address(host)
        return False          # a bare IP address is never a product page
    except ValueError:
        return True


async def is_public_https_url(url: str) -> bool:
    if not url_shape_ok(url):
        return False
    host = urlparse(url).hostname or ""
    return await asyncio.to_thread(_host_is_public, host)


async def fetch_public_page(client: httpx.AsyncClient, url: str, max_redirects: int = 3) -> httpx.Response | None:
    """GET a public https page, checking every redirect hop. None if unsafe or failed."""
    current = url
    for _ in range(max_redirects + 1):
        if not await is_public_https_url(current):
            return None
        try:
            resp = await client.get(current, follow_redirects=False)
        except Exception:
            return None
        if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
            current = urljoin(current, resp.headers["location"])
            continue
        return resp
    return None


# ── Marks: Save / Tried / Not for me ─────────────────────────────────────────

def get_marks(user_id: str) -> dict:
    return _load(f"marks:{_safe_user(user_id)}", {})


def set_mark(user_id: str, item: dict) -> dict:
    uid = _safe_user(user_id)
    key = _clean(item.get("key"), 160)
    status = _clean(item.get("status"), 20).lower()
    if not key:
        return {"status": "error", "reason": "missing key"}
    marks = get_marks(uid)
    if status in ("", "clear", "none"):
        marks.pop(key, None)
    elif status in STATUSES:
        url = _clean(item.get("url"), 500)
        marks[key] = {
            "status": status,
            "name": _clean(item.get("name"), 120),
            "url": url if url_shape_ok(url) or url.startswith("https://") else "",
            "kind": _clean(item.get("kind"), 20).lower() if _clean(item.get("kind"), 20).lower() in KINDS else "tool",
            "note": _clean(item.get("note"), 240),
            "at": datetime.now(timezone.utc).isoformat(),
        }
        if len(marks) > MAX_MARKS:
            oldest = sorted(marks.items(), key=lambda kv: kv[1].get("at", ""))[: len(marks) - MAX_MARKS]
            for k, _ in oldest:
                marks.pop(k, None)
    else:
        return {"status": "error", "reason": "unknown status"}
    _save(f"marks:{uid}", marks)
    _remember_user(uid)
    return {"status": "ok", "marks": marks}


def all_marks() -> dict:
    """Every user's marks merged (newest wins). Used to shape next week's picks."""
    merged: dict = {}
    for uid in _load("users", []):
        for key, mark in get_marks(uid).items():
            if key not in merged or mark.get("at", "") > merged[key].get("at", ""):
                merged[key] = mark
    return merged


# ── Watch list ────────────────────────────────────────────────────────────────

def get_watchlist(user_id: str) -> list:
    return _load(f"watch:{_safe_user(user_id)}", [])


async def add_watch(user_id: str, name: str, url: str) -> dict:
    uid = _safe_user(user_id)
    name = _clean(name, 80)
    url = _clean(url, 400)
    if not name:
        return {"status": "error", "reason": "Give the tool a name."}
    if not await is_public_https_url(url):
        return {"status": "error", "reason": "Use a public https page, like the tool's pricing or free plan page."}
    items = get_watchlist(uid)
    if any(i.get("url") == url for i in items):
        return {"status": "ok", "watchlist": items}
    if len(items) >= profile.WATCH_MAX_PER_USER:
        return {"status": "error", "reason": f"The watch list holds up to {profile.WATCH_MAX_PER_USER} tools. Remove one first."}
    items.append({"name": name, "url": url, "added_at": datetime.now(timezone.utc).isoformat()})
    _save(f"watch:{uid}", items)
    _remember_user(uid)
    return {"status": "ok", "watchlist": items}


def remove_watch(user_id: str, url: str) -> dict:
    uid = _safe_user(user_id)
    items = [i for i in get_watchlist(uid) if i.get("url") != url]
    _save(f"watch:{uid}", items)
    return {"status": "ok", "watchlist": items}


def all_watch_pages() -> list[dict]:
    """Every user's watch list, deduplicated by URL, for the daily page check."""
    seen: set[str] = set()
    out = []
    if not _upstash_base():
        return out
    for uid in _load("users", []):
        for item in get_watchlist(uid):
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                out.append({"name": item.get("name", url), "url": url})
    return out[:30]
