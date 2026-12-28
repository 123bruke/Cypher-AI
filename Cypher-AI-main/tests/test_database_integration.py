"""Real PostgreSQL integration tests against an isolated test database.

These tests are skipped with a clear message when PostgreSQL is unreachable.
They do not count as proof of connectivity when skipped.
"""
import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from backend.core.database import (
    create_engine_from_settings,
    dispose_engine,
    get_session_factory,
)
from backend.core.settings import get_settings
from tests.conftest import apply_db_env, reset_settings


async def _make_engine(test_db_env: str) -> AsyncEngine:
    return create_engine_from_settings(get_settings())


@pytest.fixture
def db_engine(test_db_env):
    engine = asyncio.run(_make_engine(test_db_env))
    try:
        yield engine
    finally:
        asyncio.run(engine.dispose())


def test_select_one_with_async_connection(db_engine) -> None:
    async def run() -> None:
        async with db_engine.connect() as conn:
            value = (await conn.execute(text("SELECT 1"))).scalar_one()
        assert value == 1

    asyncio.run(run())


def test_session_creation_and_closure(test_db_env) -> None:
    async def run() -> None:
        factory = get_session_factory()
        async with factory() as session:
            assert isinstance(session, AsyncSession)
            value = (await session.execute(text("SELECT 1"))).scalar_one()
            assert value == 1
        assert not session.is_active

    asyncio.run(run())


def test_commit_then_rollback_behavior(db_engine) -> None:
    async def run() -> None:
        async with db_engine.begin() as conn:
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS _cypher_test_rollback "
                    "(id serial PRIMARY KEY, val text NOT NULL)"
                )
            )
        try:
            # Transaction that commits.
            async with db_engine.connect() as conn:
                trans = await conn.begin()
                await conn.execute(
                    text("INSERT INTO _cypher_test_rollback (val) VALUES ('kept')")
                )
                await trans.commit()

            # Transaction that rolls back.
            async with db_engine.connect() as conn:
                trans = await conn.begin()
                await conn.execute(
                    text("INSERT INTO _cypher_test_rollback (val) VALUES ('dropped')")
                )
                await trans.rollback()

            async with db_engine.connect() as conn:
                rows = (
                    await conn.execute(
                        text("SELECT val FROM _cypher_test_rollback ORDER BY val")
                    )
                ).scalars().all()
            assert rows == ["kept"]
        finally:
            async with db_engine.begin() as conn:
                await conn.execute(text("DROP TABLE IF EXISTS _cypher_test_rollback"))

    asyncio.run(run())


def test_get_db_rolls_back_real_transaction(test_db_env) -> None:
    async def run() -> None:
        engine = create_engine_from_settings(get_settings())
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    text(
                        "CREATE TABLE IF NOT EXISTS _cypher_test_getdb "
                        "(id serial PRIMARY KEY, val text NOT NULL)"
                    )
                )
            try:
                from backend.core.database import get_db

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
                    await conn.execute(
                        text("DROP TABLE IF EXISTS _cypher_test_getdb")
                    )
        finally:
            await dispose_engine()

    asyncio.run(run())


def test_dispose_engine_after_real_use(test_db_env) -> None:
    async def run() -> None:
        engine = create_engine_from_settings(get_settings())
        async with engine.connect() as conn:
            assert (await conn.execute(text("SELECT 1"))).scalar_one() == 1
        await engine.dispose()
        assert engine.pool.size() == 0

    asyncio.run(run())
