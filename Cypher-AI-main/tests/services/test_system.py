"""Unit tests for system service helpers."""
from backend.core.database.lifecycle import reset_database_lifecycle
from backend.core.schemas import (
    HealthResponse,
    LivenessResponse,
    ReadinessResponse,
)
from backend.core.settings import get_settings
from backend.services.system import (
    build_health,
    build_liveness,
    check_database_ready,
)


def test_build_health_returns_schema():
    settings = get_settings()
    result = build_health(settings)
    assert isinstance(result, HealthResponse)
    assert result.status == "ok"
    assert result.app == settings.app_name
    assert result.version == settings.app_version


def test_build_liveness_returns_schema():
    reset_database_lifecycle()
    settings = get_settings()
    result = build_liveness(settings)
    assert isinstance(result, LivenessResponse)
    assert result.status == "alive"
    assert result.database_lifecycle == "new"


async def _fake_ok_session():
    class S:
        async def execute(self, statement):
            return None

    return S()


def test_check_database_ready_ok():
    import asyncio

    async def run():
        class S:
            async def execute(self, statement):
                return None

        return await check_database_ready(S())

    result = asyncio.run(run())
    assert isinstance(result, ReadinessResponse)
    assert result.status == "ready"
    assert result.database == "connected"


def test_check_database_ready_failure_raises_api_exception():
    import asyncio

    from backend.core.exceptions import ApiException

    async def run():
        class S:
            async def execute(self, statement):
                raise RuntimeError("secret dsn")

        try:
            await check_database_ready(S())
        except ApiException as exc:
            return exc

    exc = asyncio.run(run())
    assert exc.status_code == 503
    assert exc.detail == "Database unavailable"
    assert "secret" not in str(exc)
