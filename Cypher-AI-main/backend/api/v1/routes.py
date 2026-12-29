"""Cypher-AI API v1 router placeholder.

Add your v1 endpoints here. Import and include in app/api/routes.py.
"""
from fastapi import APIRouter

from backend.api.v1.health import router as health_router
from backend.core.schemas import APIInfoResponse, APIRootResponse, HealthResponse
from backend.core.settings import get_settings
from backend.services.system import build_api_info, build_api_root, build_health

router = APIRouter()
router.include_router(health_router)


@router.get("/", response_model=APIRootResponse, tags=["system"], summary="API root")
async def root() -> APIRootResponse:
    """Return a short message for the API v1 root."""
    return build_api_root()


@router.get("/info", response_model=APIInfoResponse, tags=["system"], summary="API information")
async def api_info() -> APIInfoResponse:
    """Return API version and status information."""
    return build_api_info()


@router.get("/health", response_model=HealthResponse, tags=["health"], summary="Versioned health check")
async def v1_health() -> HealthResponse:
    """Return the application health status."""
    return build_health(get_settings())
