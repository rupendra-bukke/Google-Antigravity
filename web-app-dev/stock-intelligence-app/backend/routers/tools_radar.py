"""Tools Radar: free tools, GitHub repos and free-tier status API routes."""

from fastapi import APIRouter, Depends

from services.auth_guard import require_authenticated_user
from services.tools_radar import get_tools_radar_snapshot, request_manual_refresh

router = APIRouter(
    prefix="/api/v1",
    tags=["tools-radar"],
    dependencies=[Depends(require_authenticated_user)],
)


@router.get("/tools-radar")
async def tools_radar_endpoint():
    """This week's edition and the latest daily finds. Reads the cache only."""
    return get_tools_radar_snapshot()


@router.post("/tools-radar/refresh")
async def tools_radar_refresh_endpoint():
    """Start a fresh scan + edition in the background. Rate limited (one per 6 hours)."""
    return request_manual_refresh()
