"""FastAPI application factory for Cypher-AI backend."""
from fastapi import FastAPI
from fastapi.exceptions import HTTPException, RequestValidationError, ResponseValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request

from backend.api import api_router
from backend.api.v1 import router as v1_router
from backend.core.config import API_V1_STR
from backend.core.exceptions import (
    ApiException,
    api_exception_handler,
    database_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    integrity_error_handler,
    pydantic_validation_error_handler,
    response_validation_exception_handler,
    validation_exception_handler,
)
from backend.core.lifecycle import create_lifespan
from backend.core.middleware import RequestContextMiddleware
from backend.core.schemas import HealthResponse
from backend.core.settings import get_settings
from backend.services.system import build_health


def _build_404_app() -> object:
    """Build an ASGI app that returns the standard error envelope for 404."""

    async def not_found_asgi(scope: dict, receive: callable, send: callable) -> None:
        request = Request(scope, receive=receive, send=send)
        response = http_exception_handler(request, HTTPException(404, "Not Found"))
        await response(scope, receive, send)

    return not_found_asgi


def create_application() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    application.router.lifespan_context = create_lifespan(application)
    application.add_middleware(RequestContextMiddleware)

    # --- Exception handlers ---
    # Starlette picks the most specific handler for the raised exception.
    application.add_exception_handler(Exception, generic_exception_handler)
    application.add_exception_handler(
        StarletteHTTPException, http_exception_handler
    )
    application.add_exception_handler(
        RequestValidationError, validation_exception_handler
    )
    application.add_exception_handler(
        ValidationError, pydantic_validation_error_handler
    )
    application.add_exception_handler(
        ResponseValidationError, response_validation_exception_handler
    )
    application.add_exception_handler(ApiException, api_exception_handler)
    application.add_exception_handler(IntegrityError, integrity_error_handler)
    application.add_exception_handler(SQLAlchemyError, database_exception_handler)

    # Override Starlette's default 404 handler for a consistent error shape.
    # Starlette 0.27.x stores the fallback handler as `router.default`.
    if getattr(application.router, "default", None) is not None:
        application.router.default = _build_404_app()

    # --- CORS middleware (environment-driven) ---
    origins = [
        origin.strip()
        for origin in settings.cors_origins.split(",")
        if origin.strip()
    ]
    allow_all = "*" in origins and len(origins) == 1

    if allow_all:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    else:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins or ["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # --- Central API router (versioned under /api/v1) ---
    application.include_router(api_router, prefix=API_V1_STR)

    # --- Health endpoint (root-level) ---
    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["health"],
        summary="Health check",
    )
    async def health_check() -> HealthResponse:
        return build_health(settings)

    return application


app = create_application()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "backend.app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
