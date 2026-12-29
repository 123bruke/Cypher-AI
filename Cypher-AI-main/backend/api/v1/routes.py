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


@router.get("/", response_model=APIRootResponse)
async def root() -> APIRootResponse:
    return build_api_root()


@router.get("/info", response_model=APIInfoResponse)
async def api_info() -> APIInfoResponse:
    return build_api_info()


@router.get("/health", response_model=HealthResponse)
async def v1_health() -> HealthResponse:
    return build_health(get_settings())
