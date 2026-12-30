"""Data & AI Pulse: weekly learning strategy report API routes."""

from fastapi import APIRouter, Depends

from services.auth_guard import require_authenticated_user
from services.learning_report import get_learning_report_snapshot, request_manual_refresh

router = APIRouter(
    prefix="/api/v1",
    tags=["learning-report"],
    dependencies=[Depends(require_authenticated_user)],
)


@router.get("/learning-report")
async def learning_report_endpoint():
    """Latest weekly learning strategy report. Reads the cache only (no Gemini call)."""
    return get_learning_report_snapshot()


@router.post("/learning-report/refresh")
async def learning_report_refresh_endpoint():
    """Start a fresh report in the background. Rate limited (one per 6 hours)."""
    return request_manual_refresh()
