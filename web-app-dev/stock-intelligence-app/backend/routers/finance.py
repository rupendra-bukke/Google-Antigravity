"""Owner-only personal finance API.

Data routes need three things:
1. a valid Supabase login,
2. an email listed in FINANCE_ALLOWED_EMAILS (empty list = nobody),
3. an unlock token from POST /unlock (or /set-pin the first time), which
   checks the Finance PIN.

/access only needs a login, so the menu can hide Finance for other accounts.
"""

from fastapi import APIRouter, Body, Depends, Query, Response

from services.auth_guard import is_finance_owner, require_authenticated_user, require_finance_owner
from services.finance_lock import (
    change_pin,
    check_pin_and_issue,
    lock_now,
    pin_state,
    require_unlocked,
    set_first_pin,
    unlock_header,
)
from services.finance_sheet import read_finance

router = APIRouter(prefix="/api/v1/finance", tags=["finance"])


@router.get("/access")
async def finance_access(response: Response, user: dict = Depends(require_authenticated_user)):
    """Whether this login may see the Finance page. Says nothing else to other accounts."""
    response.headers["Cache-Control"] = "no-store"
    if not is_finance_owner(user):
        return {"allowed": False}
    return {"allowed": True, **(await pin_state())}


@router.post("/unlock")
async def finance_unlock(
    response: Response,
    pin: str = Body(..., embed=True, max_length=32),
    user: dict = Depends(require_finance_owner),
):
    """Check the PIN and return a short-lived unlock token."""
    response.headers["Cache-Control"] = "no-store"
    return await check_pin_and_issue(user, pin)


@router.post("/set-pin")
async def finance_set_pin(
    response: Response,
    pin: str = Body(..., embed=True, max_length=32),
    user: dict = Depends(require_finance_owner),
):
    """Save the first PIN (only while none is set). Returns an unlock token."""
    response.headers["Cache-Control"] = "no-store"
    return await set_first_pin(user, pin)


@router.post("/change-pin")
async def finance_change_pin(
    response: Response,
    current_pin: str = Body(..., max_length=32),
    new_pin: str = Body(..., max_length=32),
    user: dict = Depends(require_finance_owner),
    unlock: str | None = Depends(unlock_header),
):
    """Change the PIN. Needs an unlock token and the current PIN."""
    response.headers["Cache-Control"] = "no-store"
    return await change_pin(user, unlock, current_pin, new_pin)


@router.post("/lock")
async def finance_lock(user: dict = Depends(require_finance_owner)):
    """End every unlock token for this login (used by Lock now and auto-lock)."""
    lock_now(user)
    return {"locked": True}


@router.get("/data")
async def finance_data(
    response: Response,
    refresh: bool = Query(default=False),
    user: dict = Depends(require_finance_owner),
    unlock: str | None = Depends(unlock_header),
):
    """All finance tabs as rows of {header: value}. Never cached by browsers."""
    response.headers["Cache-Control"] = "no-store"
    require_unlocked(user, unlock)
    return await read_finance(force=refresh)
