"""Application lifespan hook for startup and shutdown logic."""
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI

from backend.core.database import dispose_engine, get_engine
from backend.core.logging import get_logger, setup_logging
from backend.core.settings import get_settings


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
            logger.info(
                "Database engine initialized (%s)",
                engine.url.render_as_string(hide_password=True),
            )
        except Exception as exc:
            logger.error(
                "Database engine initialization failed: %s", type(exc).__name__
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

    return lifespan
