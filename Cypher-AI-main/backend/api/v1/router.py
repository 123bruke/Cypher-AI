"""Aggregated router for API version 1.

All v1 domain routers are registered here. This keeps the version prefix
and router registration in one place.
"""

from fastapi import APIRouter

from backend.api.v1.diseases import router as diseases_router
from backend.api.v1.genes import router as genes_router
from backend.api.v1.health import router as health_router
from backend.api.v1.pathways import router as pathways_router
from backend.api.v1.proteins import router as proteins_router
from backend.api.v1.routes import router as routes_router

router = APIRouter()
router.include_router(routes_router)
router.include_router(health_router)
router.include_router(genes_router)
router.include_router(proteins_router)
router.include_router(diseases_router)
router.include_router(pathways_router)
