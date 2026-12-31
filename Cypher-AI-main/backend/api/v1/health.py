"""Health endpoints that check external dependencies."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database import get_db
from backend.core.schemas import (
    LivenessResponse,
    ProvidersHealthResponse,
    ReadinessResponse,
)
from backend.core.settings import get_settings
from backend.services.providers.availability import check_providers_health
from backend.services.system import build_liveness, check_database_ready

router = APIRouter(prefix="/health", tags=["health"])


@router.get(
    "/live",
    response_model=LivenessResponse,
    summary="Liveness check",
)
async def health_live() -> LivenessResponse:
    """Report that the process is running without touching the database."""
    return build_liveness(get_settings())


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Database readiness check",
    responses={503: {"description": "PostgreSQL is unavailable"}},
)
async def health_ready(db: AsyncSession = Depends(get_db)) -> ReadinessResponse:
    """Check that PostgreSQL answers a lightweight query."""
    return await check_database_ready(db)


@router.get(
    "/providers",
    response_model=ProvidersHealthResponse,
    summary="External provider health and reliability status",
)
async def health_providers(
    check: bool = Query(
        default=False,
        description="Run live availability checks against each provider",
    ),
) -> ProvidersHealthResponse:
    """Return provider metrics, circuit state, and optional live checks."""
    return await check_providers_health(check_live=check)
