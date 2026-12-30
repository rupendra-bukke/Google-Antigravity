"""Free stock search for the Watchlist page.

Sources, in order:
1. NSE equity list (public CSV), downloaded at most once a week and cached in
   Upstash + memory. Matching runs locally, so typing costs no API calls.
2. Yahoo Finance search (free, no key), only when the NSE list is missing or
   finds no match. Results are cached per query, and a 429 starts a
   cooldown so the app never hammers it.
3. The fixed Watchlist options (indices + default stocks), always available.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time

import httpx

from services.ai_decision import cache_get, cache_set, logger

NSE_LIST_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
NSE_LIST_CACHE_KEY = "stock_search:nse_list:v1"
NSE_LIST_TTL_SECONDS = 7 * 24 * 3600
NSE_LIST_RETRY_SECONDS = 30 * 60

YAHOO_SEARCH_URL = "https://query2.finance.yahoo.com/v1/finance/search"
YAHOO_COOLDOWN_SECONDS = 10 * 60

QUERY_CACHE_PREFIX = "stock_search:q:v1:"
QUERY_CACHE_TTL_SECONDS = 24 * 3600
MAX_RESULTS = 8

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "*/*",
}

# Yahoo-style symbol for NSE/BSE stocks, e.g. TATAMOTORS.NS, M&M.NS, 500325.BO
SYMBOL_PATTERN = re.compile(r"^[A-Z0-9&\-]{1,20}\.(NS|BO)$")

_nse_list: list[dict] | None = None
_nse_by_symbol: dict[str, str] = {}
_nse_next_try = 0.0
_yahoo_blocked_until = 0.0
_query_memo: dict[str, tuple[float, dict]] = {}
_QUERY_MEMO_MAX = 400


def is_valid_symbol(symbol: str) -> bool:
    return bool(SYMBOL_PATTERN.match((symbol or "").strip().upper()))


def _clean_label(name: str) -> str:
    name = re.sub(r"\s+", " ", (name or "").strip())
    for suffix in (" Limited", " Ltd.", " Ltd"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    return name.upper()[:60]


def _set_nse_list(rows: list[dict]) -> None:
    global _nse_list, _nse_by_symbol
    _nse_list = rows
    _nse_by_symbol = {row["s"]: row["n"] for row in rows}


def _download_nse_list() -> list[dict]:
    resp = httpx.get(NSE_LIST_URL, headers=_HEADERS, timeout=12, follow_redirects=True)
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    rows: list[dict] = []
    for raw in reader:
        row = {(k or "").strip().upper(): (v or "").strip() for k, v in raw.items()}
        symbol = row.get("SYMBOL", "").upper()
        name = row.get("NAME OF COMPANY", "")
        if symbol and name:
            rows.append({"s": symbol, "n": _clean_label(name)})
    if len(rows) < 500:
        raise ValueError(f"NSE list looks incomplete ({len(rows)} rows)")
    return rows


def _ensure_nse_list() -> list[dict] | None:
    """Memory -> Upstash -> NSE download. Never raises."""
    global _nse_next_try
    if _nse_list is not None:
        return _nse_list

    cached = cache_get(NSE_LIST_CACHE_KEY)
    if cached:
        try:
            rows = json.loads(cached)
            if isinstance(rows, list) and rows:
                _set_nse_list(rows)
                return _nse_list
        except Exception:
            pass

    if time.time() < _nse_next_try:
        return None
    try:
        rows = _download_nse_list()
        _set_nse_list(rows)
        cache_set(NSE_LIST_CACHE_KEY, json.dumps(rows, separators=(",", ":")), NSE_LIST_TTL_SECONDS)
        logger.info("Stock search: NSE list loaded (%d symbols)", len(rows))
        return _nse_list
    except Exception as exc:
        _nse_next_try = time.time() + NSE_LIST_RETRY_SECONDS
        logger.warning("Stock search: NSE list download failed: %s", exc)
        return None


def _rank(query: str, symbol: str, name: str) -> int | None:
    """Lower is better. None means no match."""
    q = query.upper()
    if symbol == q:
        return 0
    if symbol.startswith(q):
        return 1
    if name.startswith(q):
        return 2
    words = name.split()
    if any(word.startswith(q) for word in words):
        return 3
    compact = q.replace(" ", "")
    if compact and compact in name.replace(" ", ""):
        return 4
    if q in symbol:
        return 5
    return None


def _match_nse(query: str, rows: list[dict]) -> list[dict]:
    scored = []
    for row in rows:
        score = _rank(query, row["s"], row["n"])
        if score is not None:
            scored.append((score, len(row["s"]), row["s"], row))
    scored.sort(key=lambda item: item[:3])
    return [
        {"symbol": f"{row['s']}.NS", "label": row["n"], "kind": "stock", "exchange": "NSE"}
        for *_, row in scored[:MAX_RESULTS]
    ]


def _match_options(query: str, options: list[dict]) -> list[dict]:
    out = []
    for item in options:
        base = item["symbol"].replace("^", "").split(".")[0].upper()
        if _rank(query, base, item["label"].upper()) is not None:
            out.append({
                "symbol": item["symbol"],
                "label": item["label"],
                "kind": item["kind"],
                "exchange": "INDEX" if item["kind"] == "index" else "NSE",
            })
    return out


def _search_yahoo(query: str) -> list[dict] | None:
    """Returns None when Yahoo is unavailable (cooldown, error)."""
    global _yahoo_blocked_until
    if time.time() < _yahoo_blocked_until:
        return None
    try:
        resp = httpx.get(
            YAHOO_SEARCH_URL,
            params={"q": query, "quotesCount": 15, "newsCount": 0, "listsCount": 0},
            headers=_HEADERS,
            timeout=8,
        )
        if resp.status_code == 429:
            _yahoo_blocked_until = time.time() + YAHOO_COOLDOWN_SECONDS
            logger.warning("Stock search: Yahoo rate limited, cooling down")
            return None
        resp.raise_for_status()
        quotes = resp.json().get("quotes") or []
    except Exception as exc:
        logger.warning("Stock search: Yahoo search failed: %s", exc)
        return None

    out = []
    for quote in quotes:
        symbol = str(quote.get("symbol") or "").upper()
        if not is_valid_symbol(symbol):
            continue
        if str(quote.get("quoteType") or "").upper() not in {"EQUITY", "ETF"}:
            continue
        name = quote.get("longname") or quote.get("shortname") or symbol.split(".")[0]
        out.append({
            "symbol": symbol,
            "label": _clean_label(str(name)),
            "kind": "stock",
            "exchange": "NSE" if symbol.endswith(".NS") else "BSE",
        })
    # NSE first, then BSE
    out.sort(key=lambda item: 0 if item["exchange"] == "NSE" else 1)
    return out


def _merge(*groups: list[dict]) -> list[dict]:
    seen: set[str] = set()
    merged: list[dict] = []
    for group in groups:
        for item in group:
            if item["symbol"] in seen:
                continue
            seen.add(item["symbol"])
            merged.append(item)
    return merged[:MAX_RESULTS]


def search_stocks(query: str, options: list[dict]) -> dict:
    """Blocking (uses httpx sync); call from a thread."""
    q = re.sub(r"\s+", " ", (query or "").strip())[:40]
    if q.upper().endswith((".NS", ".BO")):
        q = q[:-3]
    if len(q) < 2:
        return {"items": [], "source": "none", "query": q}

    memo_key = q.upper()
    hit = _query_memo.get(memo_key)
    if hit and time.time() - hit[0] < QUERY_CACHE_TTL_SECONDS:
        return hit[1]

    option_hits = _match_options(q, options)
    rows = _ensure_nse_list()
    nse_hits = _match_nse(q, rows) if rows else []
    source = "nse-list" if rows else "built-in"

    yahoo_hits: list[dict] = []
    redis_key = QUERY_CACHE_PREFIX + hashlib.md5(memo_key.encode()).hexdigest()
    if not nse_hits:
        cached = cache_get(redis_key)
        if cached:
            try:
                payload = json.loads(cached)
                if isinstance(payload, dict):
                    _remember(memo_key, payload)
                    return payload
            except Exception:
                pass
        found = _search_yahoo(q)
        if found is not None:
            yahoo_hits = found
            source = "nse-list+yahoo" if rows else "yahoo"

    payload = {
        "items": _merge(option_hits, nse_hits, yahoo_hits),
        "source": source,
        "query": q,
    }
    if yahoo_hits or rows:
        _remember(memo_key, payload)
        if yahoo_hits:
            cache_set(redis_key, json.dumps(payload), QUERY_CACHE_TTL_SECONDS)
    return payload


def _remember(key: str, payload: dict) -> None:
    if len(_query_memo) >= _QUERY_MEMO_MAX:
        _query_memo.pop(next(iter(_query_memo)))
    _query_memo[key] = (time.time(), payload)


def lookup_label(symbol: str) -> str | None:
    """Company name for an NSE symbol from the cached list, if loaded."""
    symbol = (symbol or "").upper()
    if symbol.endswith(".NS"):
        return _nse_by_symbol.get(symbol[:-3])
    return None
