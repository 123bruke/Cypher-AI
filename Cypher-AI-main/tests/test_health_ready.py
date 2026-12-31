"""Tests for the database readiness endpoint GET /api/v1/health/ready."""
import asyncio

from starlette.testclient import TestClient

import backend.core.database.engine as engine_module
from backend.app.main import create_application
from backend.core.database import get_db
from backend.core.settings import get_settings
from tests.conftest import apply_db_env, reset_engine, reset_settings


class OkSession:
    async def execute(self, statement):
        return None

    async def rollback(self) -> None:
        pass

    async def close(self) -> None:
        pass


class FailingSession:
    """Session whose query fails with an internal message that must not leak."""

    async def execute(self, statement):
        raise RuntimeError(
            "connection failed for postgresql://secret_user:super-secret@host/db"
        )

    async def rollback(self) -> None:
        pass

    async def close(self) -> None:
        pass


def _override_db(fakesession):
    async def override():
        yield fakesession

    return override


def test_ready_returns_200_when_database_answers(fresh_app) -> None:
    fresh_app.dependency_overrides[get_db] = _override_db(OkSession())
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "connected"}


def test_ready_returns_safe_503_when_query_fails(fresh_app) -> None:
    fresh_app.dependency_overrides[get_db] = _override_db(FailingSession())
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert body["error"]["message"] == "Database unavailable"
    assert body["error"]["status"] == 503
    assert "secret" not in response.text
    assert "postgresql://" not in response.text


def test_ready_returns_503_when_database_is_unreachable(fresh_app, monkeypatch) -> None:
    # Use a valid but non-listening port on localhost: real connection failure.
    apply_db_env(monkeypatch, "postgresql+asyncpg://postgres@127.0.0.1:55433/nope")
    try:
        app = create_application()
        with TestClient(app) as client:
            response = client.get("/api/v1/health/ready")
        assert response.status_code == 503
        body = response.json()
        assert body["error"]["code"] == "DATABASE_UNAVAILABLE"
        assert body["error"]["message"] == "Database unavailable"
        assert "nope" not in response.text
        assert "55433" not in response.text
    finally:
        reset_settings()


def test_ready_works_against_real_test_database(test_db_env) -> None:
    app = create_application()
    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "connected"}


def test_day1_health_endpoints_still_work(test_db_env) -> None:
    app = create_application()
    with TestClient(app) as client:
        root_health = client.get("/health")
        v1_health = client.get("/api/v1/health")
        info = client.get("/api/v1/info")
        docs = client.get("/docs")
        schema = client.get("/openapi.json")
    assert root_health.status_code == 200
    assert root_health.json()["status"] == "ok"
    assert v1_health.status_code == 200
    assert v1_health.json()["status"] == "ok"
    assert info.status_code == 200
    assert info.json()["success"] is True
    assert docs.status_code == 200
    assert "/api/v1/health/ready" in schema.json()["paths"]


def test_lifespan_disposes_engine_on_shutdown(test_db_env, monkeypatch) -> None:
    disposed = []

    async def fake_dispose() -> None:
        disposed.append(True)

    monkeypatch.setattr(engine_module, "dispose_engine", fake_dispose)
    app = create_application()
    # Patch the symbol used by the database lifecycle module as well.
    import backend.core.database.lifecycle as db_lifecycle_module

    monkeypatch.setattr(db_lifecycle_module, "dispose_engine", fake_dispose)
    with TestClient(app):
        pass
    assert disposed == [True]
