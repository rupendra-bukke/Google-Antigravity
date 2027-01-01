"""Tools Radar: fit score, official free-tier page parsing and status rules."""

from datetime import date

from services import tools_radar as tr
from services.tools_radar_freetier import page_rules


def test_fit_score_prefers_stack_tools():
    n8n_like = tr.fit_score("Open-source workflow automation like n8n with a free tier", points=120, age_days=3)
    off_topic = tr.fit_score("A pixel art drawing app for kids", points=120, age_days=3)
    assert n8n_like > off_topic
    assert n8n_like >= 50


def test_fit_score_blocks_unwanted_tools():
    assert tr.fit_score("Self-hosted scraper that bypasses any captcha", points=500, age_days=1) == 0
    assert tr.is_blocked("crypto trading bot")


def test_page_rules_keeps_limits_and_drops_noise():
    html = """
    <html><head><script>var x = 1000;</script></head><body>
    <h2>Hobby</h2><p>Free forever</p>
    <li>100 GB bandwidth per month included</li>
    <li>Services sleep after 15 minutes of inactivity</li>
    <p>Last updated on Dec 12, 2026 with 750 hours</p>
    <p>Posted 3 days ago: 10 requests</p>
    </body></html>
    """
    lines = page_rules(html)
    assert "100 GB bandwidth per month included" in lines
    assert "Services sleep after 15 minutes of inactivity" in lines
    assert not any("ago" in l or "Last updated" in l for l in lines)
    assert not any("var x" in l for l in lines)


def _cands_with(evidence):
    return {"tools": {}, "catalog": {}, "repos": {}, "evidence": evidence}


def test_headline_alone_is_never_a_confirmed_change():
    cands = _cands_with({"N1": {"kind": "news", "tool_id": "render", "title": "Render changes free plan", "url": "https://example.com/a", "date": "2027-01-01"}})
    parsed = {"your_tools": [{"tool_id": "render", "status": "CHANGED", "note": "x", "evidence": ["N1"]}]}
    row = next(r for r in tr.sanitize_edition(parsed, cands, date(2027, 1, 2))["your_tools"] if r["id"] == "render")
    assert row["status"] == "WATCH"
    assert row["confirmed"] is False


def test_official_page_change_always_shows():
    cands = _cands_with({"N1": {"kind": "official", "tool_id": "upstash", "title": "OFFICIAL Pricing page changed", "url": "https://upstash.com/pricing/redis", "date": "2027-01-02", "added": ["256 MB"], "removed": ["250 MB"]}})
    parsed = {"your_tools": [{"tool_id": "upstash", "status": "OK", "note": "", "evidence": []}]}
    row = next(r for r in tr.sanitize_edition(parsed, cands, date(2027, 1, 2))["your_tools"] if r["id"] == "upstash")
    assert row["status"] == "WATCH"
    assert row["confirmed"] is True
    assert row["evidence"][0]["kind"] == "official"
