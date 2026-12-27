"""FastAPI application factory for Cypher-AI backend."""
from typing import Any

from fastapi import FastAPI, status
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from backend.api.v1 import router as v1_router
from backend.core.config import API_V1_STR
from backend.core.dependencies import get_app_settings
from backend.core.exceptions import (
    ApiException,
    api_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from backend.core.lifecycle import create_lifespan
from backend.core.schemas import HealthResponse
from backend.core.settings import get_settings


def create_application() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        openapi_url=f"{API_V1_STR}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    application.router.lifespan_context = create_lifespan(application)

    # --- Exception handlers (registered early, override all routes) ---
    application.add_exception_handler(Exception, generic_exception_handler)
    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(
        RequestValidationError, validation_exception_handler
    )
    application.add_exception_handler(ApiException, api_exception_handler)

    # --- CORS middleware (environment-driven) ---
    cors_origins_raw = settings.cors_origins
    origins = [
        origin.strip()
        for origin in cors_origins_raw.split(",")
        if origin.strip()
    ]

    # '*' with allow_credentials=True is not allowed; use explicit list.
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
            allow_origins=origins or ["*"],  # fallback if empty
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # --- API v1 router ---
    application.include_router(v1_router, prefix=API_V1_STR)

    # --- Health endpoint (root-level) ---
    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["health"],
        summary="Health check",
    )
    async def health_check() -> HealthResponse:
        return HealthResponse(
            status="ok", app=settings.app_name, version=settings.app_version
        )

    return application


def override_default_handlers(application: FastAPI) -> None:
    """Override default FastAPI/Starlette error handlers for consistent responses.

    Workaround for Starlette's built-in 404 handler returning
    {'detail': 'Not Found'} instead of our standard error envelope.
    """
    # Starlette stores exception handlers on the router object itself.
    # In starlette 0.27.x these are stored as `_exception_handlers` on
    # the APIRouter. We patch the 404 entry to use our handler.
    from starlette.routing import Route

    router = getattr(application, "router", None)
    if router is None:
        return

    # Try the private _exception_handlers dict (starlette internal)
    handlers = getattr(router, "_exception_handlers", None)
    if handlers is not None and isinstance(handlers, dict):
        handlers[404] = http_exception_handler
        return

    # Fallback: replace the 404 Route's handler if it exists
    for route in getattr(router, "routes", []):
        if isinstance(route, Route) and route.path == "/" and hasattr(route, "http_exception"):
            pass  # no direct replacement here


app = create_application()
override_default_handlers(app)


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "backend.app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
