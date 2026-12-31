import asyncio

import pytest
from fastapi.testclient import TestClient

from config import settings
from main import app
from services import alerts, market_keepalive


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "checkpoint_cron_secret", "test-secret")
    return TestClient(app)  # no "with": the scheduler and startup jobs don't run


@pytest.mark.parametrize("path", [
    "/api/v1/checkpoints/trigger?checkpoint_id=0915",
    "/api/v1/checkpoints/reconcile",
    "/api/v1/alerts/test",
    "/api/v1/alerts/daily-check",
])
def test_cron_endpoints_need_the_secret(client, path):
    assert client.post(path).status_code == 401
    assert client.post(path, headers={"X-Checkpoint-Cron-Secret": "wrong"}).status_code == 401


def test_keepalive_default_depends_on_server(monkeypatch):
    monkeypatch.delenv("MARKET_KEEPALIVE", raising=False)
    monkeypatch.setattr(settings, "app_env", "production")
    assert market_keepalive.keepalive_enabled() is True
    monkeypatch.setattr(settings, "app_env", "development")
    assert market_keepalive.keepalive_enabled() is False
    monkeypatch.setenv("MARKET_KEEPALIVE", "on")
    assert market_keepalive.keepalive_enabled() is True
    monkeypatch.setenv("MARKET_KEEPALIVE", "off")
    monkeypatch.setattr(settings, "app_env", "production")
    assert market_keepalive.keepalive_enabled() is False


def test_alerts_stay_off_until_configured(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert asyncio.run(alerts.send_alert("x")) == {"sent": False, "reason": "not_configured"}


def test_alerts_not_sent_from_dev(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.delenv("ALERTS_ON_DEV", raising=False)
    monkeypatch.setattr(settings, "app_env", "development")
    assert asyncio.run(alerts.send_alert("x")) == {"sent": False, "reason": "dev_server"}
