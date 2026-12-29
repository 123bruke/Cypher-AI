"""Central API router.

This module is the single entry point for API routing. It registers the
versioned routers so the application does not hardcode version prefixes in
every endpoint. Add a new version here when it is introduced.
"""

from fastapi import APIRouter

from backend.api.v1 import router as v1_router

api_router = APIRouter()
api_router.include_router(v1_router)
