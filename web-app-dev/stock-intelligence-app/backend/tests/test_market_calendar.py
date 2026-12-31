from datetime import date, datetime, timedelta, timezone

from routers.analyze import _fallback_next_expiry_date
from services.market_calendar import NSE_HOLIDAYS, market_calendar_payload
from services.market_data import is_indian_market_open, is_nse_trading_day

IST = timezone(timedelta(hours=5, minutes=30))


def test_listed_holidays_are_weekdays_in_their_year():
    for year, days in NSE_HOLIDAYS.items():
        assert days, year
        for iso, name in days.items():
            d = date.fromisoformat(iso)
            assert d.year == year and d.weekday() < 5 and name, iso


def test_trading_days():
    assert not is_nse_trading_day(date(2027, 1, 26))  # Republic Day
    assert not is_nse_trading_day(date(2026, 12, 25))  # Christmas
    assert not is_nse_trading_day(date(2027, 1, 2))  # Saturday
    assert is_nse_trading_day(date(2027, 1, 1))
    assert is_nse_trading_day(date(2026, 12, 31))


def test_market_closed_message_names_the_holiday():
    is_open, msg = is_indian_market_open(datetime(2027, 1, 26, 5, 0, tzinfo=timezone.utc))
    assert not is_open and "Republic Day" in msg


def test_payload_reports_missing_current_year():
    assert market_calendar_payload(2027)["has_list"] is True
    p = market_calendar_payload(2099)
    assert p["has_list"] is False and p["holidays"] == {}


def at(y, m, d):
    return datetime(y, m, d, 10, 0, tzinfo=IST)


def test_weekly_expiry_moves_back_from_a_holiday():
    # Tuesday 26 Jan 2027 is a holiday, so that week's Tuesday expiry is Monday 25 Jan.
    assert _fallback_next_expiry_date(at(2027, 1, 21), 1, "weekly") == date(2027, 1, 25)
    assert _fallback_next_expiry_date(at(2027, 1, 25), 1, "weekly") == date(2027, 1, 25)
    # On the holiday itself the next expiry is the following Tuesday.
    assert _fallback_next_expiry_date(at(2027, 1, 26), 1, "weekly") == date(2027, 2, 2)


def test_monthly_expiry_is_last_weekday_of_month():
    assert _fallback_next_expiry_date(at(2027, 3, 1), 1, "monthly_last") == date(2027, 3, 30)
    assert _fallback_next_expiry_date(at(2027, 3, 31), 1, "monthly_last") == date(2027, 4, 27)
