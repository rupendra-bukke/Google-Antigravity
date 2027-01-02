"""Tools Radar: free tools, GitHub repos, free-tier status, marks and watch list API routes."""

from fastapi import APIRouter, Body, Depends

from services import tools_radar_user as user_state
from services.auth_guard import require_authenticated_user
from services.tools_radar import get_tools_radar_snapshot, request_manual_refresh

router = APIRouter(
    prefix="/api/v1",
    tags=["tools-radar"],
    dependencies=[Depends(require_authenticated_user)],
)


@router.get("/tools-radar")
async def tools_radar_endpoint(user: dict = Depends(require_authenticated_user)):
    """This week's edition, the latest daily finds and this user's marks and watch list.
    Reads the cache only."""
    return get_tools_radar_snapshot(user_id=str(user.get("id") or ""))


@router.post("/tools-radar/refresh")
async def tools_radar_refresh_endpoint():
    """Start a fresh scan + edition in the background. Rate limited (one per 6 hours)."""
    return request_manual_refresh()


@router.post("/tools-radar/mark")
async def tools_radar_mark_endpoint(item: dict = Body(...), user: dict = Depends(require_authenticated_user)):
    """Save / Tried / Not for me on a card. status: saved | tried | dismissed | clear."""
    return user_state.set_mark(str(user.get("id") or ""), item or {})


@router.post("/tools-radar/watchlist")
async def tools_radar_watch_add(item: dict = Body(...), user: dict = Depends(require_authenticated_user)):
    """Add a free tool's pricing or free-plan page to this user's watch list."""
    return await user_state.add_watch(str(user.get("id") or ""), (item or {}).get("name", ""), (item or {}).get("url", ""))


@router.post("/tools-radar/watchlist/remove")
async def tools_radar_watch_remove(item: dict = Body(...), user: dict = Depends(require_authenticated_user)):
    """Remove a page from this user's watch list."""
    return user_state.remove_watch(str(user.get("id") or ""), (item or {}).get("url", ""))
