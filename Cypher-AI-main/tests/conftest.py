"""Shared pytest fixtures for Cypher-AI backend tests."""
import asyncio
import os
from collections.abc import Iterator

import asyncpg
import pytest
from sqlalchemy.engine import make_url
from starlette.testclient import TestClient

import backend.core.database.engine as engine_module
from backend.app.main import app, create_application
from backend.core.settings import get_settings

# Isolated test database. Override with TEST_DATABASE_URL in the environment.
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres@127.0.0.1:55432/cypher_ai_test",
)


@pytest.fixture(scope="session")
def client():
    """Function-level TestClient against the module-level app."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fresh_app():
    """A new application instance for tests that must not mutate the shared app."""
    return create_application()


@pytest.fixture
def fresh_client(fresh_app):
    with TestClient(fresh_app) as c:
        yield c


def reset_engine() -> None:
    """Drop the cached engine so the next call rebuilds it from settings."""
    engine_module._engine = None


def reset_settings() -> None:
    """Clear the cached settings and engine."""
    get_settings.cache_clear()
    reset_engine()


def apply_db_env(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    """Point the application settings at the given database URL."""
    parsed = make_url(url)
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DB_HOST", parsed.host or "127.0.0.1")
    monkeypatch.setenv("DB_PORT", str(parsed.port or 5432))
    monkeypatch.setenv("DB_USER", parsed.username or "postgres")
    monkeypatch.setenv("DB_PASSWORD", parsed.password or "")
    monkeypatch.setenv("DB_NAME", parsed.database or "cypher_ai")
    reset_settings()


async def _probe_database(url: str) -> None:
    parsed = make_url(url)
    conn = await asyncpg.connect(
        host=parsed.host or "127.0.0.1",
        port=parsed.port or 5432,
        user=parsed.username or "postgres",
        password=parsed.password or "",
        database=parsed.database or "cypher_ai",
        timeout=3,
    )
    try:
        await conn.fetchval("SELECT 1")
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def pg_available():
    """Skip integration tests with a clear reason if PostgreSQL is unavailable."""
    try:
        asyncio.run(_probe_database(TEST_DATABASE_URL))
    except Exception as exc:
        pytest.skip(
            "PostgreSQL integration tests blocked: cannot connect to test "
            f"database {TEST_DATABASE_URL!r} ({type(exc).__name__}). "
            "Set TEST_DATABASE_URL to an isolated test database."
        )
    return TEST_DATABASE_URL


@pytest.fixture
def test_db_env(pg_available, monkeypatch) -> Iterator[str]:
    """Configure the app to use the isolated test database, then clean up."""
    apply_db_env(monkeypatch, pg_available)
    yield pg_available
    # Dispose any engine created during the test.
    try:
        asyncio.run(engine_module.dispose_engine())
    except Exception:
        pass
    reset_settings()
