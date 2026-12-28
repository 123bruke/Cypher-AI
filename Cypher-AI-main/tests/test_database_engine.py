"""Tests for the asynchronous SQLAlchemy engine, factory, and base."""
import asyncio

import pytest
from sqlalchemy import Integer, String
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import (
    Base,
    create_engine_from_settings,
    dispose_engine,
    get_engine,
    get_session_factory,
)
from backend.core.database.session import create_session_factory
from backend.core.settings import CypherAISettings, get_settings
from tests.conftest import reset_settings


@pytest.fixture(autouse=True)
def _clean_engine_state():
    reset_settings()
    yield
    asyncio.run(dispose_engine())
    reset_settings()


def test_engine_from_settings_uses_asyncpg() -> None:
    settings = CypherAISettings(_env_file=None)
    engine = create_engine_from_settings(settings)
    try:
        assert isinstance(engine, AsyncEngine)
        assert engine.dialect.name == "postgresql"
        assert engine.dialect.driver == "asyncpg"
    finally:
        asyncio.run(engine.dispose())


def test_engine_enables_pool_pre_ping_and_pool_settings() -> None:
    settings = CypherAISettings(_env_file=None)
    engine = create_engine_from_settings(settings)
    try:
        pool = engine.pool
        assert pool._pre_ping is True
        assert pool.size() == settings.db_pool_size
        assert pool._max_overflow == settings.db_max_overflow
    finally:
        asyncio.run(engine.dispose())


def test_get_engine_returns_singleton() -> None:
    first = get_engine()
    second = get_engine()
    assert first is second


def test_dispose_engine_releases_singleton() -> None:
    first = get_engine()
    asyncio.run(dispose_engine())
    assert get_engine() is not first


def test_engine_uses_url_from_settings() -> None:
    assert get_engine().url.drivername == "postgresql+asyncpg"


def test_session_factory_creates_async_sessions() -> None:
    factory = get_session_factory()
    session = factory()
    try:
        assert isinstance(session, AsyncSession)
        assert session.sync_session.expire_on_commit is False
    finally:
        asyncio.run(session.close())


def test_session_factory_matches_current_engine() -> None:
    factory = get_session_factory()
    engine = get_engine()
    assert factory.kw["bind"] is engine

    # Rebuild the engine and check the factory follows it.
    asyncio.run(dispose_engine())
    new_factory = get_session_factory()
    assert new_factory.kw["bind"] is get_engine()
    assert new_factory.kw["bind"] is not engine


def test_create_session_factory_accepts_engine() -> None:
    engine = create_engine_from_settings(CypherAISettings(_env_file=None))
    try:
        factory = create_session_factory(engine)
        assert factory.kw["bind"] is engine
    finally:
        asyncio.run(engine.dispose())


def test_base_supports_model_definitions() -> None:
    class SampleModel(Base):
        __tablename__ = "sample_models"

        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        name: Mapped[str] = mapped_column(String(50))

    assert "sample_models" in Base.metadata.tables
    assert SampleModel.__tablename__ == "sample_models"

    # Do not keep the test model in shared metadata.
    Base.metadata.remove(Base.metadata.tables["sample_models"])
