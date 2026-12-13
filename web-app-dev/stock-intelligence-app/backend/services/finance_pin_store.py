"""Where the in-app Finance PIN hash is kept: Upstash Redis (already used by
this backend for checkpoints).

Only a PBKDF2 hash is stored, never the PIN. One key is shared by dev and prod
when they use the same Redis, so one PIN works on both.

Forgot the PIN? Either delete the key in the Upstash console, or set
FINANCE_PIN_RESET on Render to any new word: the backend then looks at a fresh
key, finds no PIN, and Finance shows "Set your PIN" again.
"""

from __future__ import annotations

import os

import httpx

from config import settings

BASE_KEY = "finance:pin_hash"


class PinStoreError(Exception):
    """Redis could not be read or written. Callers must fail closed."""


def pin_key() -> str:
    reset = (settings.finance_pin_reset or "").strip()
    return f"{BASE_KEY}:{reset}" if reset else BASE_KEY


def _conn() -> tuple[str, str]:
    url = os.getenv("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
    token = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip()
    for suffix in ("/set", "/get", "/keys", "/pipeline"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
    if not url or not token:
        raise PinStoreError("Upstash Redis is not configured on this server.")
    return url, token


async def _command(cmd: list[str]):
    url, token = _conn()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, json=cmd, headers={"Authorization": f"Bearer {token}"})
    except Exception as exc:  # noqa: BLE001
        raise PinStoreError("Could not reach Upstash Redis.") from exc
    if resp.status_code != 200:
        raise PinStoreError(f"Upstash Redis answered {resp.status_code}.")
    try:
        body = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise PinStoreError("Upstash Redis sent an unreadable answer.") from exc
    if "error" in body:
        raise PinStoreError("Upstash Redis refused the command.")
    return body.get("result")


async def get_hash() -> str | None:
    result = await _command(["GET", pin_key()])
    return str(result) if result else None


async def set_hash_if_empty(value: str) -> bool:
    """True if saved, False if a PIN was already there (SET NX)."""
    return (await _command(["SET", pin_key(), value, "NX"])) == "OK"


async def replace_hash(value: str) -> None:
    if (await _command(["SET", pin_key(), value])) != "OK":
        raise PinStoreError("Upstash Redis did not save the new PIN.")
