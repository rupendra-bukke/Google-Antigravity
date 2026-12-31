"""NSE trading holidays: the one list every part of the app reads.

The backend uses it for "is the market open", checkpoint jobs, AI snapshot
jobs, the market-hours self-wake and the fallback expiry dates. The frontend
reads the same list from GET /api/v1/market-calendar, so it keeps no copy.

Only weekday holidays are listed. Weekends are closed anyway.

Source: NSE's own trading-holiday circulars for the Capital Market and F&O
segments. Add next year's list when NSE publishes it (usually mid-December).
If the current year has no list, the app logs a warning, reports
"has_list": false from the endpoint and treats every weekday as a trading day.
"""

from __future__ import annotations

import logging
from datetime import date

logger = logging.getLogger(__name__)

NSE_HOLIDAYS: dict[int, dict[str, str]] = {
    # NSE circular 212/2025 (12 Dec 2025, F&O) plus circular 07/2026
    # (12 Jan 2026, Maharashtra municipal election).
    2026: {
        "2026-01-15": "Municipal Corporation Election (Maharashtra)",
        "2026-01-26": "Republic Day",
        "2026-03-03": "Holi",
        "2026-03-26": "Shri Ram Navami",
        "2026-03-31": "Shri Mahavir Jayanti",
        "2026-04-03": "Good Friday",
        "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
        "2026-05-01": "Maharashtra Day",
        "2026-05-28": "Bakri Id",
        "2026-06-26": "Muharram",
        "2026-09-14": "Ganesh Chaturthi",
        "2026-10-02": "Mahatma Gandhi Jayanti",
        "2026-10-20": "Dussehra",
        "2026-11-10": "Diwali-Balipratipada",
        "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
        "2026-12-25": "Christmas",
    },
    # NSE circulars 173/2026 (Capital Market) and 179/2026 (F&O), 22 Dec 2026.
    # Muhurat trading on 29 Oct 2027; NSE will announce its timings later.
    2027: {
        "2027-01-26": "Republic Day",
        "2027-03-10": "Id-Ul-Fitr (Ramadan Eid)",
        "2027-03-22": "Holi",
        "2027-03-26": "Good Friday",
        "2027-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
        "2027-04-15": "Shri Ram Navami",
        "2027-04-19": "Shri Mahavir Jayanti",
        "2027-05-17": "Bakri Id",
        "2027-06-16": "Muharram",
        "2027-10-29": "Diwali Laxmi Pujan (Muhurat trading)",
    },
}

_warned_years: set[int] = set()


def has_holiday_list(year: int) -> bool:
    return year in NSE_HOLIDAYS


def _warn_if_missing(year: int) -> None:
    if year not in NSE_HOLIDAYS and year not in _warned_years:
        _warned_years.add(year)
        logger.warning(
            "[MARKET-CALENDAR] No NSE holiday list for %s. Every weekday counts as a "
            "trading day until it is added to services/market_calendar.py.",
            year,
        )


def nse_holiday_name(day: date) -> str | None:
    """Holiday name if NSE is closed on this weekday for a holiday, else None."""
    _warn_if_missing(day.year)
    return NSE_HOLIDAYS.get(day.year, {}).get(day.isoformat())


def is_nse_holiday(day: date) -> bool:
    return nse_holiday_name(day) is not None


def market_calendar_payload(current_year: int) -> dict:
    """Holiday list for last, this and next year, for the frontend.

    has_list is about the current year only; next year's list often comes late.
    """
    _warn_if_missing(current_year)
    years = [current_year - 1, current_year, current_year + 1]
    holidays: dict[str, str] = {}
    for year in years:
        holidays.update(NSE_HOLIDAYS.get(year, {}))
    return {
        "exchange": "NSE",
        "current_year": current_year,
        "has_list": has_holiday_list(current_year),
        "years_listed": [y for y in years if y in NSE_HOLIDAYS],
        "holidays": dict(sorted(holidays.items())),
    }
