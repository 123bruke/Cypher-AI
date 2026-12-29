"""Asynchronous session factory and FastAPI session dependency."""
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)

from backend.core.database.engine import get_engine

logger = logging.getLogger("backend")

_session_factory: async_sessionmaker[AsyncSession] | None = None
_factory_engine: AsyncEngine | None = None


def create_session_factory(
    engine: AsyncEngine | None = None,
) -> async_sessionmaker[AsyncSession]:
    """Build an asynchronous session factory bound to the given engine."""
    return async_sessionmaker(
        bind=engine or get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the shared session factory for the current engine.

    The factory is rebuilt if the engine was replaced (for example after a
    dispose/recreate cycle).
    """
    global _session_factory, _factory_engine
    engine = get_engine()
    if _session_factory is None or _factory_engine is not engine:
        _session_factory = create_session_factory(engine)
        _factory_engine = engine
    return _session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield one database session per request.

    The session is rolled back if the request raises, and always closed.
    Commits are left to the caller so a service can control transaction
    boundaries without conflicting automatic commits.
    """
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    except BaseException:
        try:
            await session.rollback()
        except Exception as exc:  # rollback can fail if the connection is down
            logger.warning("Database rollback failed: %s", type(exc).__name__)
        raise
    finally:
        await session.close()


async def get_db_transaction() -> AsyncGenerator[AsyncSession, None]:
    """Yield a session that commits on success and rolls back on failure."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        await session.commit()
    except BaseException:
        try:
            await session.rollback()
        except Exception as exc:
            logger.warning("Database rollback failed: %s", type(exc).__name__)
        raise
    finally:
        await session.close()


@asynccontextmanager
async def transaction(session: AsyncSession) -> AsyncIterator[AsyncSession]:
    """Commit on success and roll back on failure for an existing session."""
    try:
        yield session
        await session.commit()
    except BaseException:
        try:
            await session.rollback()
        except Exception as exc:
            logger.warning("Database rollback failed: %s", type(exc).__name__)
        raise


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Open, commit, and close a session for non-request code."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            try:
                await session.rollback()
            except Exception as exc:
                logger.warning("Database rollback failed: %s", type(exc).__name__)
            raise