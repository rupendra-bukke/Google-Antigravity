"""PIN lock for the owner-only Finance page.

How it works:
- The PIN is set in the app the first time (POST /set-pin). Only a PBKDF2 hash
  is kept, in Upstash Redis (services/finance_pin_store.py). FINANCE_PIN_HASH
  on Render, if set, wins over it.
- POST /unlock checks the PIN and returns a short-lived unlock token signed
  with a random key that lives only in this server process.
- GET /data refuses (423) without a valid unlock token for the same login, so
  the lock can't be skipped from the browser.
- 5 wrong PINs lock the PIN screen for 15 minutes.
- POST /lock ends every unlock token for that login at once.
- POST /change-pin needs an unlock token AND the current PIN.

If Redis can't be read, nothing is unlocked and no new PIN can be set (fail
closed). A server restart makes a new signing key, so open unlocks just ask
for the PIN again. Counters are in memory (single-process service).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import os
import secrets
import time

from fastapi import Header, HTTPException

from config import settings
from services import finance_pin_store as store

UNLOCK_TTL_SECONDS = 15 * 60
MAX_WRONG_TRIES = 5
LOCKOUT_SECONDS = 15 * 60
PIN_MIN_LEN = 4
PIN_MAX_LEN = 8
HASH_ITERATIONS = 300_000

_SIGNING_KEY = secrets.token_bytes(32)
_wrong_tries: dict[str, int] = {}
_locked_until: dict[str, float] = {}
_generation: dict[str, int] = {}

_STORE_DOWN = (
    "Could not reach the PIN store (Upstash Redis) on this server, so Finance stays locked. "
    "Check UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN on Render."
)


# ---------- hashing ----------

def make_hash(pin: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, HASH_ITERATIONS)
    return f"pbkdf2_sha256:{HASH_ITERATIONS}:{base64.b64encode(salt).decode()}:{base64.b64encode(digest).decode()}"


def _parse_hash(stored: str) -> tuple[int, bytes, bytes]:
    """'pbkdf2_sha256:<iterations>:<salt b64>:<hash b64>' -> parts."""
    try:
        algo, iterations, salt_b64, hash_b64 = stored.strip().split(":")
        if algo != "pbkdf2_sha256":
            raise ValueError("unknown algorithm")
        rounds = int(iterations)
        if rounds < 100_000:
            raise ValueError("too few iterations")
        return rounds, base64.b64decode(salt_b64), base64.b64decode(hash_b64)
    except Exception as exc:  # noqa: BLE001 - any bad format is a setup error
        raise HTTPException(
            status_code=503,
            detail="The saved Finance PIN is not valid. Reset it (see FINANCE_PAGE.md, Forgot your PIN).",
        ) from exc


def _pin_matches(pin: str, stored: str) -> bool:
    rounds, salt, expected = _parse_hash(stored)
    actual = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(actual, expected)


def _valid_shape(pin: str) -> bool:
    return pin.isdigit() and PIN_MIN_LEN <= len(pin) <= PIN_MAX_LEN


def _env_override() -> str:
    return (settings.finance_pin_hash or "").strip()


async def current_hash() -> tuple[str | None, str]:
    """(hash or None, source). source is 'render' or 'app'. 503 if the store is down."""
    env = _env_override()
    if env:
        return env, "render"
    try:
        return await store.get_hash(), "app"
    except store.PinStoreError as exc:
        raise HTTPException(status_code=503, detail=_STORE_DOWN) from exc


async def pin_state() -> dict:
    """For /access: {'pinState': 'set'|'not_set'|'unavailable', 'pinSource': ...}."""
    try:
        stored, source = await current_hash()
    except HTTPException:
        return {"pinState": "unavailable", "pinMessage": _STORE_DOWN}
    return {"pinState": "set" if stored else "not_set", "pinSource": source}


# ---------- tokens ----------

def _user_key(user: dict) -> str:
    return str(user.get("id") or user.get("email") or "").strip()


def _sign(payload: str) -> str:
    sig = hmac.new(_SIGNING_KEY, payload.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")


def _issue(user: dict) -> dict:
    key = _user_key(user)
    gen = _generation.get(key, 0)
    exp = int(time.time()) + UNLOCK_TTL_SECONDS
    payload = f"{key}|{gen}|{exp}"
    token = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=") + "." + _sign(payload)
    return {"token": token, "expiresInSeconds": UNLOCK_TTL_SECONDS}


def token_is_valid(user: dict, token: str | None) -> bool:
    if not token or "." not in token:
        return False
    body, sig = token.rsplit(".", 1)
    try:
        payload = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode("utf-8")
        key, gen, exp = payload.rsplit("|", 2)
        gen_i, exp_i = int(gen), int(exp)
    except Exception:  # noqa: BLE001 - any garbage is just "locked"
        return False
    if not hmac.compare_digest(sig, _sign(payload)):
        return False
    return key == _user_key(user) and gen_i == _generation.get(key, 0) and exp_i > time.time()


def lock_now(user: dict) -> None:
    """End every unlock token for this login."""
    key = _user_key(user)
    _generation[key] = _generation.get(key, 0) + 1


def require_unlocked(user: dict, token: str | None) -> None:
    if not token_is_valid(user, token):
        raise HTTPException(status_code=423, detail="Finance is locked. Enter your PIN.")


def unlock_header(x_finance_unlock: str | None = Header(default=None, alias="X-Finance-Unlock")) -> str | None:
    return x_finance_unlock


# ---------- PIN checks ----------

async def _check_with_limits(user: dict, pin: str, stored: str) -> None:
    """Raise 401/429 on a wrong PIN, counting tries. Returns quietly if right."""
    key = _user_key(user)
    now = time.time()
    until = _locked_until.get(key, 0)
    if until > now:
        minutes = max(1, int((until - now + 59) // 60))
        raise HTTPException(status_code=429, detail=f"Too many wrong PINs. Try again in {minutes} minute(s).")

    pin = (pin or "").strip()
    # PBKDF2 is slow on purpose; keep it off the event loop.
    ok = _valid_shape(pin) and await asyncio.to_thread(_pin_matches, pin, stored)
    if ok:
        _wrong_tries.pop(key, None)
        _locked_until.pop(key, None)
        return

    tries = _wrong_tries.get(key, 0) + 1
    if tries >= MAX_WRONG_TRIES:
        _wrong_tries.pop(key, None)
        _locked_until[key] = now + LOCKOUT_SECONDS
        raise HTTPException(status_code=429, detail=f"Too many wrong PINs. Try again in {LOCKOUT_SECONDS // 60} minutes.")
    _wrong_tries[key] = tries
    left = MAX_WRONG_TRIES - tries
    raise HTTPException(status_code=401, detail=f"Wrong PIN. {left} tr{'y' if left == 1 else 'ies'} left.")


async def check_pin_and_issue(user: dict, pin: str) -> dict:
    stored, _ = await current_hash()
    if not stored:
        raise HTTPException(status_code=409, detail="No PIN is set yet. Set your PIN first.")
    await _check_with_limits(user, pin, stored)
    return _issue(user)


async def set_first_pin(user: dict, pin: str) -> dict:
    """Save the first PIN. Works only while no PIN exists."""
    pin = (pin or "").strip()
    if not _valid_shape(pin):
        raise HTTPException(status_code=400, detail=f"The PIN must be {PIN_MIN_LEN} to {PIN_MAX_LEN} digits.")
    stored, _ = await current_hash()  # 503 if the store is down: never treat that as "no PIN"
    if stored:
        raise HTTPException(status_code=409, detail="A PIN is already set. Enter it to unlock.")
    new_hash = await asyncio.to_thread(make_hash, pin)
    try:
        saved = await store.set_hash_if_empty(new_hash)
    except store.PinStoreError as exc:
        raise HTTPException(status_code=503, detail=_STORE_DOWN) from exc
    if not saved:
        raise HTTPException(status_code=409, detail="A PIN is already set. Enter it to unlock.")
    lock_now(user)  # end anything older, then start fresh
    return _issue(user)


async def change_pin(user: dict, token: str | None, current_pin: str, new_pin: str) -> dict:
    """Change the in-app PIN. Needs an unlock token and the current PIN."""
    require_unlocked(user, token)
    if _env_override():
        raise HTTPException(
            status_code=409,
            detail="Your PIN is set on Render (FINANCE_PIN_HASH), so it can't be changed here. Remove that setting to manage the PIN in the app.",
        )
    new_pin = (new_pin or "").strip()
    if not _valid_shape(new_pin):
        raise HTTPException(status_code=400, detail=f"The new PIN must be {PIN_MIN_LEN} to {PIN_MAX_LEN} digits.")
    stored, _ = await current_hash()
    if not stored:
        raise HTTPException(status_code=409, detail="No PIN is set yet. Set your PIN first.")
    await _check_with_limits(user, current_pin, stored)
    new_hash = await asyncio.to_thread(make_hash, new_pin)
    try:
        await store.replace_hash(new_hash)
    except store.PinStoreError as exc:
        raise HTTPException(status_code=503, detail=_STORE_DOWN) from exc
    lock_now(user)  # other open unlocks end
    return _issue(user)
