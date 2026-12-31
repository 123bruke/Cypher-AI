"""Application services for the existing system endpoints.

Routes stay thin. They call these functions and return schema instances.
"""
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database.lifecycle import get_database_lifecycle
from backend.core.exceptions import ApiException
from backend.core.schemas import (
    APIInfoData,
    APIInfoResponse,
    APIRootResponse,
    HealthResponse,
    LivenessResponse,
    MessageData,
    ReadinessResponse,
)
from backend.core.settings import CypherAISettings

logger = logging.getLogger("backend")


def build_api_root() -> APIRootResponse:
    """Return the response for the API v1 root endpoint."""
    return APIRootResponse(data=MessageData(message="Cypher-AI API v1"))


def build_api_info() -> APIInfoResponse:
    """Return the response for the API information endpoint."""
    return APIInfoResponse(data=APIInfoData(version="v1", status="operational"))


def build_health(settings: CypherAISettings) -> HealthResponse:
    """Return the response for the health endpoint."""
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
    )


def build_liveness(settings: CypherAISettings) -> LivenessResponse:
    """Return the liveness response without touching the database."""
    return LivenessResponse(
        status="alive",
        app=settings.app_name,
        version=settings.app_version,
        database_lifecycle=get_database_lifecycle().state,
    )


async def check_database_ready(db: AsyncSession) -> ReadinessResponse:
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
