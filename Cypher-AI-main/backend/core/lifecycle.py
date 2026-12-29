"""Application lifespan hook for startup and shutdown logic."""
import logging
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

from fastapi import FastAPI

import backend.core.database.engine as engine_module
import backend.core.database.session as session_module
import backend.core.http_client as http_client_module

# Keep module-level names so tests can monkeypatch either this module or the
# underlying implementation module, mirroring the engine disposal tests.
from backend.core.settings import get_settings
from backend.core.logging import get_logger, setup_logging


def get_engine():
    """Return the shared engine, delegating to the implementation module."""
    return engine_module.get_engine()


async def dispose_engine() -> None:
    """Dispose the shared engine, delegating to the implementation module."""
    await engine_module.dispose_engine()


def get_session_factory():
    """Return the shared session factory."""
    return session_module.get_session_factory()


def get_http_client():
    """Return the shared HTTP client."""
    return http_client_module.get_http_client()


async def close_http_client() -> None:
    """Close the shared HTTP client."""
    await http_client_module.close_http_client()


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
        # Shared HTTP client for external providers. Created lazily if needed,
        # but initialize it here so startup owns its lifecycle.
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