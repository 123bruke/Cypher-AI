"""Health endpoints that check external dependencies."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database import get_db
from backend.core.schemas import ReadinessResponse
from backend.services.system import check_database_ready

router = APIRouter(prefix="/health", tags=["health"])


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Database readiness check",
    responses={503: {"description": "PostgreSQL is unavailable"}},
)
async def health_ready(db: AsyncSession = Depends(get_db)) -> ReadinessResponse:
    """Check that PostgreSQL answers a lightweight query."""
    return await check_database_ready(db)
