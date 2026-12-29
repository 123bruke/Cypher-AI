"""Centralized asynchronous SQLAlchemy engine for PostgreSQL."""
import logging

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from backend.core.settings import CypherAISettings, get_settings

logger = logging.getLogger("backend")

_engine: AsyncEngine | None = None


def create_engine_from_settings(settings: CypherAISettings) -> AsyncEngine:
    """Build an asynchronous PostgreSQL engine from settings."""
    return create_async_engine(
        settings.async_database_url,
        echo=settings.db_echo,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=settings.db_pool_pre_ping,
        pool_reset_on_return="rollback",
        connect_args={"timeout": settings.db_connect_timeout},
    )


def get_engine() -> AsyncEngine:
    """Return the process-wide engine, creating it on first use."""
    global _engine
    if _engine is None:
        _engine = create_engine_from_settings(get_settings())
    return _engine


async def dispose_engine() -> None:
    """Dispose the process-wide engine and release its connections."""
    global _engine
    if _engine is not None:
        engine = _engine
        _engine = None
        await engine.dispose()