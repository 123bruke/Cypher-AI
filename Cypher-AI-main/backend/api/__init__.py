"""API router assembly."""
from backend.api.router import api_router
from backend.api.v1 import router as v1_router

__all__ = ["api_router", "v1_router"]
