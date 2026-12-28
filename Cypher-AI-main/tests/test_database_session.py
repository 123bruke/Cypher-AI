"""Unit tests for session dependency management (no database required)."""
import asyncio

import pytest

import backend.core.database.session as session_module
from backend.core.database import get_db


class FakeSession:
    """Minimal AsyncSession stand-in that records lifecycle calls."""

    def __init__(self, fail_rollback: bool = False) -> None:
        self.rolled_back = False
        self.closed = False
        self.fail_rollback = fail_rollback

    async def rollback(self) -> None:
        if self.fail_rollback:
            raise RuntimeError("rollback failed")
        self.rolled_back = True

    async def close(self) -> None:
        self.closed = True


def _factory_for(fake: FakeSession):
    """Return a replacement get_session_factory that yields the fake session."""
    return lambda: (lambda: fake)


def test_get_db_yields_session_and_closes_it(monkeypatch) -> None:
    fake = FakeSession()
    monkeypatch.setattr(session_module, "get_session_factory", _factory_for(fake))

    async def run() -> None:
        gen = get_db()
        session = await gen.__anext__()
        assert session is fake
        with pytest.raises(StopAsyncIteration):
            await gen.__anext__()

    asyncio.run(run())
    assert fake.closed is True
    assert fake.rolled_back is False


def test_get_db_rolls_back_and_closes_on_error(monkeypatch) -> None:
    fake = FakeSession()
    monkeypatch.setattr(session_module, "get_session_factory", _factory_for(fake))

    async def run() -> None:
        gen = get_db()
        await gen.__anext__()
        with pytest.raises(ValueError, match="boom"):
            await gen.athrow(ValueError("boom"))

    asyncio.run(run())
    assert fake.rolled_back is True
    assert fake.closed is True


def test_get_db_still_closes_when_rollback_fails(monkeypatch) -> None:
    fake = FakeSession(fail_rollback=True)
    monkeypatch.setattr(session_module, "get_session_factory", _factory_for(fake))

    async def run() -> None:
        gen = get_db()
        await gen.__anext__()
        with pytest.raises(ValueError, match="boom"):
            await gen.athrow(ValueError("boom"))

    asyncio.run(run())
    assert fake.rolled_back is False
    assert fake.closed is True


def test_get_db_creates_new_session_per_request(monkeypatch) -> None:
    sessions = [FakeSession(), FakeSession()]
    monkeypatch.setattr(
        session_module, "get_session_factory", lambda: (lambda: sessions.pop())
    )

    async def take_one() -> object:
        gen = get_db()
        session = await gen.__anext__()
        try:
            await gen.__anext__()
        except StopAsyncIteration:
            pass
        return session

    first = asyncio.run(take_one())
    second = asyncio.run(take_one())
    assert first is not second
