import asyncio
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from config import settings
from main import app
from services import stack_review as sr


def test_version_gap():
    assert sr.version_gap("14.2.35", "16.5.3") == "MAJOR"
    assert sr.version_gap("^2.100.1", "2.101.0") == "MINOR"
    assert sr.version_gap("0.170.8", "0.170.9") == "PATCH"
    assert sr.version_gap("3.2.7", "3.2.7") == "CURRENT"
    assert sr.version_gap("", "1.0.0") == "UNKNOWN"


def test_read_requirements_and_package_json():
    reqs = sr.read_requirements("fastapi==0.170.8\nuvicorn[standard]==0.58.0  # web\n# x\nrequests>=2\n")
    assert reqs == {"fastapi": "0.170.8", "uvicorn": "0.58.0"}
    pkg = sr.read_package_json('{"dependencies": {"next": "14.2.35", "react": "^18.3.1"}, "devDependencies": {"vitest": "~3.2.7"}}')
    assert pkg == {"next": "14.2.35", "react": "18.3.1", "vitest": "3.2.7"}


def test_rules_review_marks_major_gaps():
    versions = {"next": {"used": "14.2.35", "latest": "16.5.3", "gap": "MAJOR"}}
    review = sr.rules_review(versions, {"vercel": {"status": "CHANGED"}})
    by_id = {c["id"]: c for c in review["components"]}
    assert by_id["frontend"]["verdict"] == "UPGRADE"
    assert "free-plan" in by_id["vercel"]["reason"]
    assert len(review["components"]) == len(sr.STACK)


def test_sanitize_review_fills_every_part_and_strips_bad_values():
    parsed = {
        "overall": "plan changes",
        "components": [{"id": "ai", "verdict": "replace", "reason": "<b>x</b>", "effort": "huge",
                        "alternatives": [{"name": "A", "why": "b"}, {"name": "B"}, {"name": "C"}]}],
    }
    review = sr.sanitize_review(parsed)
    assert review["overall"] == "PLAN_CHANGES"
    ai = next(c for c in review["components"] if c["id"] == "ai")
    assert ai["verdict"] == "REPLACE" and ai["reason"] == "x" and ai["effort"] == "SMALL"
    assert len(ai["alternatives"]) == 2
    assert len(review["components"]) == len(sr.STACK)


def test_monthly_slot():
    first_early = sr.IST.localize(datetime(2027, 2, 1, 7, 0))
    assert sr._before_monthly_slot(first_early)
    assert sr.next_scheduled(first_early).strftime("%Y-%m-%d %H") == "2027-02-01 08"
    later = sr.IST.localize(datetime(2027, 12, 15, 9, 0))
    assert sr.next_scheduled(later).strftime("%Y-%m-%d %H") == "2028-01-01 08"
    assert sr.month_id(later) == "2027-12"


def test_generate_falls_back_to_rules_without_gemini(monkeypatch):
    async def fake_versions(client):
        return {"next": {"registry": "npm", "used": "14.2.35", "latest": "16.5.3", "gap": "MAJOR"}}

    async def fake_news(client, ist_now):
        return {}

    saved = {}
    monkeypatch.setattr(sr, "collect_versions", fake_versions)
    monkeypatch.setattr(sr, "collect_news", fake_news)
    monkeypatch.setattr(sr, "collect_freetier", lambda: {})
    monkeypatch.setattr(sr, "_load", lambda name: None)
    monkeypatch.setattr(sr, "_save", lambda name, value, ttl: saved.__setitem__(name, value))
    monkeypatch.setattr(settings, "gemini_api_key", "")
    result = asyncio.run(sr.generate_stack_review(force=True, trigger="test"))
    assert result["status"] == "saved" and result["mode"] == "rules"
    month = next(k for k in saved if k.startswith("month:"))
    review = saved[month]
    assert review["counts"]["UPGRADE"] >= 1
    assert all("name" in c and "packages" in c for c in review["components"])


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "checkpoint_cron_secret", "test-secret")
    return TestClient(app)


def test_review_is_public_but_refresh_and_cron_are_not(client, monkeypatch):
    monkeypatch.setattr(sr, "_load", lambda name: None)
    resp = client.get("/api/v1/stack-review")
    assert resp.status_code == 200 and resp.json()["review"] is None
    assert client.post("/api/v1/stack-review/refresh").status_code in (401, 503)
    assert client.post("/api/v1/stack-review/cron-generate").status_code == 401
