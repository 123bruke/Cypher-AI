"""Database lifecycle manager for startup and shutdown.

This module coordinates the existing database pieces (engine, session factory,
and schema) during application startup and shutdown. It keeps the current
best-effort behavior: a database outage does not stop startup, and the
readiness endpoint reports it.
"""
import logging

from sqlalchemy.ext.asyncio import AsyncEngine

from backend.core.database.engine import dispose_engine, get_engine
from backend.core.database.schema import create_tables
from backend.core.database.session import get_session_factory
from backend.core.settings import CypherAISettings, get_settings

logger = logging.getLogger("backend")

STATE_NEW = "new"
STATE_STARTED = "started"
STATE_STOPPED = "stopped"


class DatabaseLifecycle:
    """Track and run the database startup and shutdown steps."""

    def __init__(self, settings: CypherAISettings | None = None) -> None:
        self._settings = settings
        self._state = STATE_NEW

    @property
    def state(self) -> str:
        return self._state

    @property
    def is_started(self) -> bool:
        return self._state == STATE_STARTED

    async def startup(self, *, create_schema: bool = True) -> AsyncEngine:
        """Build the engine and session factory, then create missing tables."""
        if self._state == STATE_STARTED:
            return get_engine()

        # Keep settings cached/loaded on startup, even when unused directly.
        self._settings = self._settings or get_settings()
        try:
            engine = get_engine()
            get_session_factory()
            logger.info(
                "Database engine initialized (%s)",
                engine.url.render_as_string(hide_password=True),
            )
        except Exception as exc:
            self._state = STATE_STOPPED
            logger.error(
                "Database engine initialization failed: %s", type(exc).__name__
            )
            raise

        if create_schema:
            try:
                await create_tables()
                logger.info("Database tables initialized")
            except Exception as exc:
                logger.warning(
                    "Database table initialization skipped: %s",
                    type(exc).__name__,
                )

        self._state = STATE_STARTED
        return engine

    async def shutdown(self) -> None:
        """Dispose the engine and release its connections."""
        if self._state == STATE_STOPPED:
            return
        try:
            await dispose_engine()
            logger.info("Database engine disposed")
        except Exception as exc:
            logger.warning(
                "Database engine cleanup failed: %s", type(exc).__name__
            )
        finally:
            self._state = STATE_STOPPED


_lifecycle = DatabaseLifecycle()


async def start_database(*, create_schema: bool = True) -> AsyncEngine:
    """Run the shared database startup sequence."""
    return await _lifecycle.startup(create_schema=create_schema)


async def shutdown_database() -> None:
    """Run the shared database shutdown sequence."""
    await _lifecycle.shutdown()


def get_database_lifecycle() -> DatabaseLifecycle:
    """Return the shared database lifecycle manager."""
    return _lifecycle


def reset_database_lifecycle() -> None:
    """Reset the shared manager state (used by tests)."""
    global _lifecycle
    _lifecycle = DatabaseLifecycle()
