"""About this app: monthly stack review API routes.

GET is public on purpose: the About page is also a portfolio page that opens
without signing in. It only reads the saved review (no AI call, no personal
data). Refresh needs a signed-in user.
"""

from fastapi import APIRouter, Depends

from services.auth_guard import require_authenticated_user
from services.stack_review import get_stack_review_snapshot, request_manual_refresh

router = APIRouter(prefix="/api/v1", tags=["stack-review"])


@router.get("/stack-review")
async def stack_review_endpoint():
    """This month's stack review and the short history. Reads the cache only."""
    return get_stack_review_snapshot()


@router.post("/stack-review/refresh", dependencies=[Depends(require_authenticated_user)])
async def stack_review_refresh_endpoint():
    """Start a fresh review in the background. Rate limited (one per 6 hours)."""
    return request_manual_refresh()
