"""Unit tests for the database lifecycle manager (no database required)."""
import asyncio
import logging

import pytest

import backend.core.database.lifecycle as lifecycle_module
from backend.core.database.lifecycle import (
    DatabaseLifecycle,
    get_database_lifecycle,
    reset_database_lifecycle,
)


class FakeUrl:
    def render_as_string(self, hide_password: bool = True) -> str:
        return "postgresql+asyncpg://postgres:***@localhost/db"


class FakeEngine:
    def __init__(self) -> None:
        self.url = FakeUrl()


class _ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def _capture_logs():
    handler = _ListHandler()
    logging.getLogger("backend").addHandler(handler)
    return handler


@pytest.fixture(autouse=True)
def _restore_shared_state():
    reset_database_lifecycle()
    yield
    reset_database_lifecycle()


def test_startup_builds_engine_and_tables(monkeypatch):
    engine = FakeEngine()
    events = []

    monkeypatch.setattr(lifecycle_module, "get_engine", lambda: engine)
    monkeypatch.setattr(
        lifecycle_module,
        "get_session_factory",
        lambda: events.append("session_factory"),
    )

    async def create_tables():
        events.append("create_tables")

    monkeypatch.setattr(lifecycle_module, "create_tables", create_tables)

    manager = DatabaseLifecycle()
    result = asyncio.run(manager.startup())

    assert result is engine
    assert manager.state == "started"
    assert manager.is_started is True
    assert events == ["session_factory", "create_tables"]


def test_startup_logs_url_without_password(monkeypatch, caplog):
    class SecretUrl:
        def render_as_string(self, hide_password: bool = True) -> str:
            assert hide_password is True
            return "postgresql+asyncpg://postgres:***@localhost/db"

    class Engine:
        url = SecretUrl()

    monkeypatch.setattr(lifecycle_module, "get_engine", lambda: Engine())
    monkeypatch.setattr(lifecycle_module, "get_session_factory", lambda: object())

    async def create_tables():
        pass

    monkeypatch.setattr(lifecycle_module, "create_tables", create_tables)

    with caplog.at_level("INFO", logger="backend"):
        asyncio.run(DatabaseLifecycle().startup())

    assert "Database engine initialized" in caplog.text
    assert "Database tables initialized" in caplog.text
    assert "super-secret" not in caplog.text


def test_startup_is_idempotent(monkeypatch):
    engine = FakeEngine()
    calls = {"tables": 0}

    monkeypatch.setattr(lifecycle_module, "get_engine", lambda: engine)
    monkeypatch.setattr(lifecycle_module, "get_session_factory", lambda: object())

    async def create_tables():
        calls["tables"] += 1

    monkeypatch.setattr(lifecycle_module, "create_tables", create_tables)

    manager = DatabaseLifecycle()

    async def run():
        first = await manager.startup()
        second = await manager.startup()
        return first, second

    first, second = asyncio.run(run())
    assert first is second is engine
    assert calls["tables"] == 1


def test_startup_skips_tables_when_create_tables_fails(monkeypatch):
    engine = FakeEngine()
    monkeypatch.setattr(lifecycle_module, "get_engine", lambda: engine)
    monkeypatch.setattr(lifecycle_module, "get_session_factory", lambda: object())

    async def create_tables():
        raise ConnectionError("database down")

    monkeypatch.setattr(lifecycle_module, "create_tables", create_tables)

    handler = _capture_logs()
    try:
        manager = DatabaseLifecycle()
        result = asyncio.run(manager.startup())
    finally:
        logging.getLogger("backend").removeHandler(handler)

    assert result is engine
    assert manager.is_started is True
    assert any("initialization skipped" in m for m in handler.messages)
    assert all("database down" not in m for m in handler.messages)


def test_startup_raises_when_engine_fails(monkeypatch):
    def broken_engine():
        raise RuntimeError("bad configuration")

    monkeypatch.setattr(lifecycle_module, "get_engine", broken_engine)

    manager = DatabaseLifecycle()
    with pytest.raises(RuntimeError):
        asyncio.run(manager.startup())

    assert manager.state == "stopped"
    assert manager.is_started is False


def test_startup_can_skip_schema(monkeypatch):
    engine = FakeEngine()
    monkeypatch.setattr(lifecycle_module, "get_engine", lambda: engine)
    monkeypatch.setattr(lifecycle_module, "get_session_factory", lambda: object())
    monkeypatch.setattr(
        lifecycle_module,
        "create_tables",
        lambda: (_ for _ in ()).throw(AssertionError("should not run")),
    )

    manager = DatabaseLifecycle()
    asyncio.run(manager.startup(create_schema=False))
    assert manager.is_started is True


def test_shutdown_disposes_engine_once_and_is_idempotent(monkeypatch):
    disposed = {"count": 0}

    async def dispose_engine():
        disposed["count"] += 1

    monkeypatch.setattr(lifecycle_module, "dispose_engine", dispose_engine)
    monkeypatch.setattr(lifecycle_module, "get_engine", lambda: FakeEngine())
    monkeypatch.setattr(lifecycle_module, "get_session_factory", lambda: object())

    async def create_tables():
        pass

    monkeypatch.setattr(lifecycle_module, "create_tables", create_tables)

    manager = DatabaseLifecycle()

    async def run():
        await manager.startup()
        await manager.shutdown()
        await manager.shutdown()

    asyncio.run(run())
    assert manager.state == "stopped"
    assert disposed["count"] == 1


def test_shutdown_swallows_cleanup_error(monkeypatch):
    async def broken_dispose():
        raise RuntimeError("secret cleanup detail")

    monkeypatch.setattr(lifecycle_module, "dispose_engine", broken_dispose)

    handler = _capture_logs()
    try:
        manager = DatabaseLifecycle()
        asyncio.run(manager.shutdown())
    finally:
        logging.getLogger("backend").removeHandler(handler)

    assert manager.state == "stopped"
    assert any("cleanup failed" in m for m in handler.messages)
    assert all("secret cleanup detail" not in m for m in handler.messages)


def test_shared_lifecycle_helpers_use_singleton(monkeypatch):
    manager = get_database_lifecycle()
    assert get_database_lifecycle() is manager

    engine = FakeEngine()
    monkeypatch.setattr(lifecycle_module, "get_engine", lambda: engine)
    monkeypatch.setattr(lifecycle_module, "get_session_factory", lambda: object())

    async def create_tables():
        pass

    async def dispose_engine():
        pass

    monkeypatch.setattr(lifecycle_module, "create_tables", create_tables)
    monkeypatch.setattr(lifecycle_module, "dispose_engine", dispose_engine)

    async def run():
        await lifecycle_module.start_database()
        assert manager.is_started is True
        await lifecycle_module.shutdown_database()
        assert manager.state == "stopped"

    asyncio.run(run())

    reset_database_lifecycle()
    assert get_database_lifecycle() is not manager
