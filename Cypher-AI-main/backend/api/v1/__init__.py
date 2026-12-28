"""Cypher-AI API v1 router placeholder.

Add your v1 endpoints here. Import and include in app/api/routes.py.
"""
from fastapi import APIRouter, Depends

from backend.api.v1.health import router as health_router
from backend.core.schemas import BaseResponse, HealthResponse
from backend.core.settings import get_settings

router = APIRouter()
router.include_router(health_router)


@router.get("/")
async def root() -> BaseResponse:
    return BaseResponse(data={"message": "Cypher-AI API v1"})


@router.get("/info")
async def api_info() -> BaseResponse:
    return BaseResponse(
        data={"version": "v1", "status": "operational"}
    )


@router.get("/health")
async def v1_health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
    )
