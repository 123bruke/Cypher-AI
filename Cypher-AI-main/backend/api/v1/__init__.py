"""v1 API router package.

The routes live in ``backend/api/v1/routes.py``. This package re-exports the
router for ``backend/api/__init__.py`` and the application factory.
"""
from backend.api.v1.routes import router

__all__ = ["router"]
