"""Tests for application startup and shutdown lifecycle."""
import logging

from starlette.testclient import TestClient

from backend.app.main import create_application
from tests.conftest import apply_db_env, reset_settings


class _ListHandler(logging.Handler):
    """Collect log messages into a list."""

    def __init__(self):
        super().__init__()
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def _capture_backend_logs():
    handler = _ListHandler()
    logging.getLogger("backend").addHandler(handler)
    return handler


def test_lifespan_runs_on_startup_and_shutdown():
    application = create_application()
    handler = _capture_backend_logs()
    try:
        with TestClient(application) as client:
            response = client.get("/health")
            assert response.status_code == 200
    finally:
        logging.getLogger("backend").removeHandler(handler)

    assert any("starting up" in m for m in handler.messages)
    assert any("shutting down" in m for m in handler.messages)


def test_startup_initializes_database_engine_without_leaking_password(
    monkeypatch,
):
    apply_db_env(
        monkeypatch,
        "postgresql+asyncpg://postgres:super-secret@127.0.0.1:55432/cypher_ai_test",
    )
    application = create_application()
    handler = _capture_backend_logs()
    try:
        with TestClient(application) as client:
            assert client.get("/health").status_code == 200
    finally:
        logging.getLogger("backend").removeHandler(handler)
        reset_settings()

    assert any("Database engine initialized" in m for m in handler.messages)
    assert all("super-secret" not in m for m in handler.messages)


def test_logging_is_configured_on_startup():
    application = create_application()
    with TestClient(application) as client:
        client.get("/health")
    root = logging.getLogger()
    assert root.handlers
