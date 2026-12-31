"""Tests for health and readiness endpoints with the database lifecycle."""
import pytest
from starlette.testclient import TestClient

from backend.core.database.lifecycle import (
    STATE_NEW,
    STATE_STARTED,
    STATE_STOPPED,
    DatabaseLifecycle,
    reset_database_lifecycle,
)
import backend.core.database.lifecycle as lifecycle_module
from backend.core.schemas import LivenessResponse


@pytest.fixture(autouse=True)
def _reset_lifecycle():
    reset_database_lifecycle()
    yield
    reset_database_lifecycle()


def test_liveness_returns_200_without_database(fresh_app):
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "alive"
    assert body["database_lifecycle"] in {STATE_NEW, STATE_STARTED}
    assert LivenessResponse(**body).status == "alive"


def test_liveness_reports_database_lifecycle_state(fresh_app):
    with TestClient(fresh_app) as client:
        started = client.get("/api/v1/health/live").json()
        lifecycle_module.get_database_lifecycle()._state = STATE_STOPPED
        stopped = client.get("/api/v1/health/live").json()

    assert started["database_lifecycle"] == STATE_STARTED
    assert stopped["database_lifecycle"] == STATE_STOPPED


def test_liveness_does_not_call_database(monkeypatch, fresh_app):
    def fail():
        raise AssertionError("database must not be touched for liveness")

    with TestClient(fresh_app) as client:
        monkeypatch.setattr(lifecycle_module, "get_engine", fail)
        response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_readiness_is_registered_alongside_liveness(fresh_app):
    with TestClient(fresh_app) as client:
        schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    assert "/api/v1/health/live" in paths
    assert "/api/v1/health/ready" in paths


def test_database_lifecycle_stops_after_app_shutdown(fresh_app):
    with TestClient(fresh_app):
        pass
    assert lifecycle_module.get_database_lifecycle().state == STATE_STOPPED
