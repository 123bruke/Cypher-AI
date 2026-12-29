"""Application lifespan hook for startup and shutdown logic."""
import importlib
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

from fastapi import FastAPI

from backend.core.database.schema import create_tables
from backend.services.background import shutdown_background_tasks
from backend.core.settings import get_settings
from backend.core.logging import get_logger, setup_logging

_ENGINE_MODULES = (
    "backend.core.database.engine",
    "backend.core.database",
)
_SESSION_MODULES = (
    "backend.core.database.session",
    "backend.core.database",
)
_HTTP_MODULES = (
    "backend.core.http_client",
    "backend.core.http",
    "backend.core.http_clients",
    "backend.core.clients",
    "backend.core.external_http",
)


def _modules(names):
    result = []
    for name in names:
        try:
            result.append(importlib.import_module(name))
        except ImportError:
            continue
    return result


def get_engine():
    """Return the shared engine, checking common module locations."""
    for module in _modules(_ENGINE_MODULES):
        fn = getattr(module, "get_engine", None)
        if callable(fn):
            return fn()
    raise RuntimeError("No database engine module available")


async def dispose_engine() -> None:
    """Dispose the shared engine, checking common module locations."""
    for module in _modules(_ENGINE_MODULES):
        fn = getattr(module, "dispose_engine", None)
        if callable(fn):
            await fn()


def get_session_factory():
    """Return the shared session factory."""
    for module in _modules(_SESSION_MODULES):
        fn = getattr(module, "get_session_factory", None)
        if callable(fn):
            return fn()
    raise RuntimeError("No session factory module available")


def get_http_client():
    """Return the shared HTTP client."""
    for module in _modules(_HTTP_MODULES):
        fn = getattr(module, "get_http_client", None)
        if callable(fn):
            return fn()
    raise RuntimeError("No HTTP client module available")


async def close_http_client() -> None:
    """Close the shared HTTP client."""
    for module in _modules(_HTTP_MODULES):
        fn = getattr(module, "close_http_client", None)
        if callable(fn):
            await fn()


def create_lifespan(app: FastAPI) -> "asynccontextmanager[Any, Any]":
    """Return an async context manager that runs startup/shutdown for the app."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        # --- Startup ---
        setup_logging()
        logger = get_logger("backend")
        logger.info("Cypher-AI backend starting up")
        settings = get_settings()
        logger.info(
            "Configuration: app=%s version=%s log_level=%s",
            app.title,
            app.version,
            settings.log_level,
        )
        # Build the pool without opening a connection. The engine connects on
        # first use, so the app still starts when PostgreSQL is down and the
        # readiness endpoint reports the outage.
        try:
            engine = get_engine()
            get_session_factory()
            logger.info(
                "Database engine initialized (%s)",
                engine.url.render_as_string(hide_password=True),
            )
        except Exception as exc:
            logger.error(
                "Database engine initialization failed: %s", type(exc).__name__
            )
            raise
        # Create missing tables best-effort. A database outage must not stop
        # startup; /health/ready reports it.
        try:
            await create_tables()
            logger.info("Database tables initialized")
        except Exception as exc:
            logger.warning(
                "Database table initialization skipped: %s", type(exc).__name__
            )
        # Shared HTTP client for external providers.
        try:
            get_http_client()
            logger.info("Shared HTTP client initialized")
        except Exception as exc:
            logger.error(
                "HTTP client initialization failed: %s", type(exc).__name__
            )
            raise
        yield
        # --- Shutdown ---
        logger.info("Cypher-AI backend shutting down")
        try:
            await shutdown_background_tasks()
            logger.info("Background tasks stopped")
        except Exception as exc:
            logger.warning(
                "Background task cleanup failed: %s", type(exc).__name__
            )
        try:
            await dispose_engine()
            logger.info("Database engine disposed")
        except Exception as exc:
            logger.warning(
                "Database engine cleanup failed: %s", type(exc).__name__
            )
        try:
            await close_http_client()
            logger.info("Shared HTTP client closed")
        except Exception as exc:
            logger.warning(
                "HTTP client cleanup failed: %s", type(exc).__name__
            )

    return lifespan