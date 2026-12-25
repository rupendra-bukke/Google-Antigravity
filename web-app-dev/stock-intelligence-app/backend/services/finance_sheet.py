"""Read the private personal finance Google Sheet for the owner-only finance page.

The Sheet stays the single source of truth. This module only reads it, with a
Google service account that has Viewer access to that one Sheet.

Settings (Render environment only, never in this public repo):
  FINANCE_SHEET_ID             id of the Google Sheet
  GOOGLE_SERVICE_ACCOUNT_JSON  the service account key JSON, pasted whole
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import date, datetime, timedelta, timezone

import httpx
from fastapi import HTTPException

from config import settings

# Tab names in the Sheet, keyed by the names the page uses.
TABS: dict[str, str] = {
    "friend": "Friend Ledger",
    "school": "School Fees",
    "schoolPayments": "School Payments",
    "chitSets": "Chit Sets",
    "chitPayments": "Chit Payments",
    "emi": "EMI",
    "loans": "Loans",
    "loanPayments": "Loan Payments",
    "debts": "Debt Settlements",
    "family": "Phupa",
    "toCheck": "To Check",
    "goldSchemes": "Gold Schemes",
    "goldPayments": "Gold Scheme Payments",
    "goldCalc": "Gold Calculator",
}

# Tabs the page can live without. If one is missing, the page still loads and
# lists it under missingTabs. Every other tab must exist.
OPTIONAL_TABS = {"schoolPayments", "goldSchemes", "goldPayments", "goldCalc"}

SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
CACHE_SECONDS = 60
IST = timezone(timedelta(hours=5, minutes=30))
SHEETS_EPOCH = date(1899, 12, 30)

_cache: dict = {"at": 0.0, "data": None}
_creds = None


def _access_token() -> str:
    """Return a short-lived Google access token for the service account."""
    global _creds
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    if _creds is None:
        try:
            info = json.loads(settings.google_service_account_json)
        except (TypeError, ValueError):
            raise HTTPException(status_code=503, detail="Finance data source is not configured correctly.")
        _creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    if not _creds.valid:
        _creds.refresh(Request())
    return _creds.token


def _serial_to_iso(value: float) -> str:
    return (SHEETS_EPOCH + timedelta(days=int(value))).isoformat()


def _is_date_header(header: str) -> bool:
    """True for date columns ("Due Date", "Paid Date"), not amounts like "Paid To Date (₹)"."""
    h = header.lower()
    return "date" in h and "to date" not in h and "₹" not in h


def rows_from_values(values: list[list]) -> list[dict]:
    """Turn a tab's cell grid into a list of {header: value} rows.

    Row 1 holds the headers. Rows with an empty first cell are skipped.
    Numbers in a column whose header mentions "date" are Sheets date serials
    and become yyyy-mm-dd text. Amount columns such as "Paid To Date (₹)" are
    left as numbers.
    """
    if len(values) < 2:
        return []
    headers = [str(h).strip() for h in values[0]]
    rows: list[dict] = []
    for raw in values[1:]:
        if not raw or raw[0] in ("", None):
            continue
        row: dict = {}
        for j, header in enumerate(headers):
            if not header:
                continue
            value = raw[j] if j < len(raw) else ""
            if _is_date_header(header) and isinstance(value, (int, float)) and not isinstance(value, bool):
                value = _serial_to_iso(value)
            row[header] = value
        rows.append(row)
    return rows


def _quote_tab(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


async def _tab_titles(token: str) -> set[str] | None:
    """Names of the tabs in the Sheet (one small metadata call), or None if that fails."""
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{settings.finance_sheet_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                url,
                params={"fields": "sheets.properties.title"},
                headers={"Authorization": f"Bearer {token}"},
            )
    except httpx.HTTPError:
        return None
    if resp.status_code >= 400:
        return None
    sheets = resp.json().get("sheets", [])
    return {str(s.get("properties", {}).get("title", "")) for s in sheets}


async def read_finance(force: bool = False) -> dict:
    """Read every finance tab in one Sheets API call, cached for a minute."""
    if not force and _cache["data"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
        return _cache["data"]

    if not settings.finance_sheet_id or not settings.google_service_account_json:
        raise HTTPException(status_code=503, detail="Finance data source is not configured.")

    token = await asyncio.to_thread(_access_token)
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{settings.finance_sheet_id}/values:batchGet"

    async def fetch(tab_keys: list[str]) -> httpx.Response:
        params: list[tuple[str, str]] = [("ranges", _quote_tab(TABS[k])) for k in tab_keys]
        params += [
            ("valueRenderOption", "UNFORMATTED_VALUE"),
            ("dateTimeRenderOption", "SERIAL_NUMBER"),
        ]
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                return await client.get(url, params=params, headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError:
            raise HTTPException(status_code=502, detail="Could not reach Google Sheets. Please retry.")

    keys = list(TABS)
    missing: list[str] = []
    resp = await fetch(keys)
    if resp.status_code == 400:
        # Google rejects the whole call when one tab is missing. Find out which
        # optional tabs are really missing and retry without just those, so the
        # page still loads and the other optional tabs still show.
        titles = await _tab_titles(token)
        if titles is None:
            drop = [k for k in keys if k in OPTIONAL_TABS]
        else:
            drop = [k for k in keys if k in OPTIONAL_TABS and TABS[k] not in titles]
        if drop:
            missing = [TABS[k] for k in drop]
            keys = [k for k in keys if k not in drop]
            resp = await fetch(keys)

    if resp.status_code in (401, 403, 404):
        raise HTTPException(status_code=502, detail="Google Sheets refused access. Check the Sheet is shared with the service account.")
    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail="Google Sheets returned an error. A tab may have been renamed. Please check the tab names.")

    value_ranges = resp.json().get("valueRanges", [])
    now = datetime.now(IST)
    data: dict = {
        "asOf": now.date().isoformat(),
        "updatedAt": now.strftime("%d %b %Y, %H:%M"),
        "tz": "Asia/Kolkata",
        "missingTabs": missing,
    }
    for key in TABS:
        data[key] = []
    for i, key in enumerate(keys):
        values = value_ranges[i].get("values", []) if i < len(value_ranges) else []
        if i >= len(value_ranges):
            data["missingTabs"].append(TABS[key])
        data[key] = rows_from_values(values)

    _cache.update(at=time.time(), data=data)
    return data
