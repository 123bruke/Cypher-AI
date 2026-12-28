"""Real PostgreSQL integration tests against an isolated test database.

These tests are skipped with a clear message when PostgreSQL is unreachable.
A skipped test is not proof of connectivity.
"""
import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from backend.core.database import (
    create_engine_from_settings,
    dispose_engine,
    get_session_factory,
)
from backend.core.settings import get_settings
from tests.conftest import reset_settings


def run_and_dispose(coro_fn: Callable[[], Awaitable[Any]]) -> Any:
    """Run an async test body and dispose the shared engine in the same loop.

    asyncpg connections are tied to the event loop that created them, so the
    engine and its pool must be released before the loop closes.
    """

    async def wrapper() -> Any:
        try:
            return await coro_fn()
        finally:
            await dispose_engine()
            reset_settings()

    return asyncio.run(wrapper())


@pytest.fixture
def db_engine(test_db_env) -> AsyncEngine:
    """Per-test engine, disposed in teardown on the same loop."""
    engine = asyncio.run(
        asyncio.sleep(0)  # placeholder to keep loop creation inline
    )
    raise AssertionError("use run_and_dispose instead")  # pragma: no cover


def test_select_one_with_async_connection(test_db_env) -> None:
    async def body() -> None:
        engine = create_engine_from_settings(get_settings())
        try:
            async with engine.connect() as conn:
                value = (await conn.execute(text("SELECT 1"))).scalar_one()
            assert value == 1
        finally:
            await engine.dispose()

    asyncio.run(body())


def test_session_creation_and_closure(test_db_env) -> None:
    async def body() -> None:
        factory = get_session_factory()
        async with factory() as session:
            assert isinstance(session, AsyncSession)
            value = (await session.execute(text("SELECT 1"))).scalar_one()
            assert value == 1
            assert session.in_transaction() is True
        assert session.in_transaction() is False

    run_and_dispose(body)


def test_commit_then_rollback_behavior(test_db_env) -> None:
    async def body() -> None:
        engine = create_engine_from_settings(get_settings())
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    text(
                        "CREATE TABLE IF NOT EXISTS _cypher_test_rollback "
                        "(id serial PRIMARY KEY, val text NOT NULL)"
                    )
                )
            try:
                # Transaction that commits.
                async with engine.connect() as conn:
                    trans = await conn.begin()
                    await conn.execute(
                        text(
                            "INSERT INTO _cypher_test_rollback (val) VALUES ('kept')"
                        )
                    )
                    await trans.commit()

                # Transaction that rolls back.
                async with engine.connect() as conn:
                    trans = await conn.begin()
                    await conn.execute(
                        text(
                            "INSERT INTO _cypher_test_rollback (val) "
                            "VALUES ('dropped')"
                        )
                    )
                    await trans.rollback()

                async with engine.connect() as conn:
                    rows = (
                        await conn.execute(
                            text(
                                "SELECT val FROM _cypher_test_rollback ORDER BY val"
                            )
                        )
                    ).scalars().all()
                assert rows == ["kept"]
            finally:
                async with engine.begin() as conn:
                    await conn.execute(
                        text("DROP TABLE IF EXISTS _cypher_test_rollback")
                    )
        finally:
            await engine.dispose()

    asyncio.run(body())


def test_get_db_rolls_back_real_transaction(test_db_env) -> None:
    async def body() -> None:
        from backend.core.database import get_db

        engine = get_session_factory().kw["bind"]
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS _cypher_test_getdb "
                    "(id serial PRIMARY KEY, val text NOT NULL)"
                )
            )
        try:
            gen = get_db()
            session = await gen.__anext__()
            await session.execute(
                text("INSERT INTO _cypher_test_getdb (val) VALUES ('temp')")
            )
            with pytest.raises(ValueError):
                await gen.athrow(ValueError("force rollback"))

            async with engine.connect() as conn:
                count = (
                    await conn.execute(
                        text("SELECT count(*) FROM _cypher_test_getdb")
                    )
                ).scalar_one()
            assert count == 0
        finally:
            async with engine.begin() as conn:
                await conn.execute(text("DROP TABLE IF EXISTS _cypher_test_getdb"))

    run_and_dispose(body)


def test_engine_pool_closes_after_dispose(test_db_env) -> None:
    async def body() -> None:
        engine = create_engine_from_settings(get_settings())
        try:
            async with engine.connect() as conn:
                assert (await conn.execute(text("SELECT 1"))).scalar_one() == 1
                assert engine.pool.checkedout() == 1
        finally:
            await engine.dispose()
        assert engine.pool.size() == 0

    asyncio.run(body)
