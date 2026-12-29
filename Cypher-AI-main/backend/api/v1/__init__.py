"""v1 API router package.

The routes live in ``backend/api/v1/routes.py`` and the domain routers
live in their own modules. This package re-exports the aggregated v1
router from ``backend/api/v1/router.py``.
"""
from backend.api.v1.router import router

__all__ = ["router"]
