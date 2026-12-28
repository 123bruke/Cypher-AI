"""Health endpoints that check external dependencies."""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database import get_db
from backend.core.exceptions import ApiException
from backend.core.schemas import ReadinessResponse

logger = logging.getLogger("backend")

router = APIRouter(prefix="/health", tags=["health"])


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Database readiness check",
    responses={503: {"description": "PostgreSQL is unavailable"}},
)
async def health_ready(db: AsyncSession = Depends(get_db)) -> ReadinessResponse:
    """Check that PostgreSQL answers a lightweight query."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        # Log only the exception type so connection details stay private.
        logger.warning("Database readiness check failed: %s", type(exc).__name__)
        raise ApiException(
            status_code=503,
            detail="Database unavailable",
            error_code="DATABASE_UNAVAILABLE",
        ) from exc
    return ReadinessResponse(status="ready", database="connected")
