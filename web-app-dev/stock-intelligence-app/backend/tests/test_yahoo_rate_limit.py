import asyncio

import pandas as pd
import pytest

from services import market_data as md


class YFRateLimitError(Exception):
    pass


def frame():
    idx = pd.date_range("2027-01-04 09:15", periods=3, freq="5min", tz="Asia/Kolkata")
    return pd.DataFrame({"Open": [1.0, 2, 3], "High": [2.0, 3, 4], "Low": [0.5, 1, 2], "Close": [1.5, 2.5, 3.5], "Volume": [10, 20, 30]}, index=idx)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(md, "_yf_last_good", {})
    monkeypatch.setattr(md, "_yf_cooldown_until", 0.0)
    monkeypatch.setattr(md, "_resolve_tv_info", lambda s: None)

    async def no_sleep(_):
        return None

    monkeypatch.setattr(md.asyncio, "sleep", no_sleep)


def test_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def flaky(symbol, interval, period):
        calls["n"] += 1
        if calls["n"] < 3:
            raise YFRateLimitError("Too Many Requests. Rate limited.")
        return frame()

    monkeypatch.setattr(md, "_yf_history_sync", flaky)
    out = asyncio.run(md.fetch_intraday("^NSEI", "5m", "5d"))
    assert calls["n"] == 3 and len(out) == 3


def test_serves_last_good_copy_when_rate_limited(monkeypatch):
    monkeypatch.setattr(md, "_yf_history_sync", lambda *a: frame())
    asyncio.run(md.fetch_intraday("^NSEI", "5m", "5d"))

    def limited(*a):
        raise YFRateLimitError("Rate limited")

    monkeypatch.setattr(md, "_yf_history_sync", limited)
    out = asyncio.run(md.fetch_intraday("^NSEI", "5m", "5d"))
    assert list(out["Close"]) == [1.5, 2.5, 3.5]


def test_raises_when_rate_limited_and_nothing_cached(monkeypatch):
    def limited(*a):
        raise YFRateLimitError("Rate limited")

    monkeypatch.setattr(md, "_yf_history_sync", limited)
    with pytest.raises(YFRateLimitError):
        asyncio.run(md.fetch_intraday("^NSEI", "5m", "5d"))


def test_other_errors_are_not_retried(monkeypatch):
    calls = {"n": 0}

    def broken(*a):
        calls["n"] += 1
        raise KeyError("boom")

    monkeypatch.setattr(md, "_yf_history_sync", broken)
    with pytest.raises(KeyError):
        asyncio.run(md.fetch_intraday("^NSEI", "5m", "5d"))
    assert calls["n"] == 1
