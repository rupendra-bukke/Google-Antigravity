"""Owner-only personal finance API.

Every route here needs a valid Supabase login AND an email listed in
FINANCE_ALLOWED_EMAILS. With no list set, every request gets 403.
"""

from fastapi import APIRouter, Depends, Query, Response

from services.auth_guard import require_finance_owner
from services.finance_sheet import read_finance

router = APIRouter(
    prefix="/api/v1/finance",
    tags=["finance"],
    dependencies=[Depends(require_finance_owner)],
)


@router.get("/data")
async def finance_data(response: Response, refresh: bool = Query(default=False)):
    """All finance tabs as rows of {header: value}. Never cached by browsers."""
    response.headers["Cache-Control"] = "no-store"
    return await read_finance(force=refresh)
