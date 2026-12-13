"""PIN lock for the owner-only Finance page.

How it works:
- FINANCE_PIN_HASH on Render holds a PBKDF2 hash of the PIN (never the PIN).
- POST /api/v1/finance/unlock checks the PIN and returns a short-lived unlock
  token signed with a random key that lives only in this server process.
- GET /api/v1/finance/data refuses (423) without a valid unlock token for the
  same login, so the lock can't be skipped from the browser.
- 5 wrong PINs lock the PIN screen for 15 minutes.
- POST /api/v1/finance/lock ends every unlock token for that login at once.

A server restart (deploy, or Render waking from sleep) makes a new key, so
every open unlock simply asks for the PIN again. Counters are in memory, which
is fine for this single-process service.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import secrets
import time

from fastapi import Header, HTTPException

from config import settings

UNLOCK_TTL_SECONDS = 15 * 60
MAX_WRONG_TRIES = 5
LOCKOUT_SECONDS = 15 * 60
PIN_MIN_LEN = 4
PIN_MAX_LEN = 8

_SIGNING_KEY = secrets.token_bytes(32)
_wrong_tries: dict[str, int] = {}
_locked_until: dict[str, float] = {}
_generation: dict[str, int] = {}


def pin_is_set() -> bool:
    return bool((settings.finance_pin_hash or "").strip())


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
            detail="The Finance PIN setting on the server is not valid. Make a new hash with scripts/make_pin_hash.py.",
        ) from exc


def _pin_matches(pin: str, stored: str) -> bool:
    rounds, salt, expected = _parse_hash(stored)
    actual = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(actual, expected)


def _user_key(user: dict) -> str:
    return str(user.get("id") or user.get("email") or "").strip()


def _sign(payload: str) -> str:
    sig = hmac.new(_SIGNING_KEY, payload.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")


async def check_pin_and_issue(user: dict, pin: str) -> dict:
    """Check the PIN for this login. Returns the unlock token on success."""
    if not pin_is_set():
        raise HTTPException(
            status_code=503,
            detail="The Finance PIN is not set up yet. Add FINANCE_PIN_HASH on Render.",
        )

    key = _user_key(user)
    now = time.time()
    until = _locked_until.get(key, 0)
    if until > now:
        minutes = max(1, int((until - now + 59) // 60))
        raise HTTPException(
            status_code=429,
            detail=f"Too many wrong PINs. Try again in {minutes} minute(s).",
        )

    pin = (pin or "").strip()
    valid_shape = pin.isdigit() and PIN_MIN_LEN <= len(pin) <= PIN_MAX_LEN
    # PBKDF2 is slow on purpose; keep it off the event loop.
    ok = valid_shape and await asyncio.to_thread(_pin_matches, pin, settings.finance_pin_hash)

    if not ok:
        tries = _wrong_tries.get(key, 0) + 1
        if tries >= MAX_WRONG_TRIES:
            _wrong_tries.pop(key, None)
            _locked_until[key] = now + LOCKOUT_SECONDS
            raise HTTPException(
                status_code=429,
                detail=f"Too many wrong PINs. Try again in {LOCKOUT_SECONDS // 60} minutes.",
            )
        _wrong_tries[key] = tries
        left = MAX_WRONG_TRIES - tries
        raise HTTPException(status_code=401, detail=f"Wrong PIN. {left} tr{'y' if left == 1 else 'ies'} left.")

    _wrong_tries.pop(key, None)
    _locked_until.pop(key, None)
    gen = _generation.get(key, 0)
    exp = int(now) + UNLOCK_TTL_SECONDS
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
    if not pin_is_set():
        raise HTTPException(
            status_code=503,
            detail="The Finance PIN is not set up yet. Add FINANCE_PIN_HASH on Render.",
        )
    if not token_is_valid(user, token):
        raise HTTPException(status_code=423, detail="Finance is locked. Enter your PIN.")


def unlock_header(x_finance_unlock: str | None = Header(default=None, alias="X-Finance-Unlock")) -> str | None:
    return x_finance_unlock
