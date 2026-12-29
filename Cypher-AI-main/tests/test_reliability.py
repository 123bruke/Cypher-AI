"""Tests for retries, circuit breakers, cancellation, tracing, and health."""
import asyncio
import time

import httpx
import pytest
from starlette.testclient import TestClient

from backend.core.database.session import transaction
from backend.core.exceptions import ExternalServiceException, ExternalTimeoutException
from backend.core.reliability import (
    CircuitBreaker,
    provider_snapshot,
    reset_reliability_state,
)
from backend.core.request_context import clean_request_id
from backend.core.schemas import ErrorResponse
from backend.core.settings import get_settings
from backend.services.background import BackgroundTaskManager
from backend.services.providers import ensembl, ncbi, uniprot
from backend.services.providers.base import (
    ProviderClientError,
    ProviderCircuitOpen,
    ProviderNotFound,
    ProviderTimeout,
    ProviderUnavailable,
    post_json,
    request_json,
    reset_transport_state,
)


@pytest.fixture(autouse=True)
def _reset_state():
    reset_reliability_state()
    reset_transport_state()
    yield
    reset_reliability_state()
    reset_transport_state()


def _settings(**updates):
    base = {
        "external_max_retries": 0,
        "external_retry_base_delay": 0.0,
        "external_retry_max_delay": 1.0,
        "external_max_concurrency": 5,
        "circuit_breaker_failure_threshold": 5,
        "circuit_breaker_recovery_timeout": 30.0,
        "external_request_timeout": 1.0,
    }
    base.update(updates)
    return get_settings().model_copy(update=base)


# --- Retries -----------------------------------------------------------------


def test_retries_temporary_server_error_then_succeeds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503, json={"error": "temporary"})
        return httpx.Response(200, json={"ok": True})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await request_json(
                "ensembl",
                "https://rest.ensembl.org/test",
                client=client,
                settings=_settings(external_max_retries=2),
            )

    assert asyncio.run(run()) == {"ok": True}
    assert len(calls) == 2
    snapshot = provider_snapshot("ensembl")
    assert snapshot["retries"] == 1
    assert snapshot["successes"] == 1
    assert snapshot["failures"] == 1


def test_retry_respects_retry_after_header():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(time.perf_counter())
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "0.05"}, json={})
        return httpx.Response(200, json={"ok": True})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            start = time.perf_counter()
            result = await request_json(
                "ncbi",
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                client=client,
                settings=_settings(external_max_retries=1),
            )
            return result, time.perf_counter() - start

    result, elapsed = asyncio.run(run())
    assert result == {"ok": True}
    assert len(calls) == 2
    assert elapsed >= 0.04


def test_retries_timeout_then_succeeds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow")
        return httpx.Response(200, json={"ok": True})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await request_json(
                "uniprot",
                "https://rest.uniprot.org/test",
                client=client,
                settings=_settings(external_max_retries=1),
            )

    assert asyncio.run(run()) == {"ok": True}
    assert len(calls) == 2
    assert provider_snapshot("uniprot")["timeouts"] == 1


def test_does_not_retry_permanent_client_error():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(400, json={"error": "bad query"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await request_json(
                "ensembl",
                "https://rest.ensembl.org/bad",
                client=client,
                settings=_settings(external_max_retries=3),
            )

    with pytest.raises(ProviderClientError):
        asyncio.run(run())
    assert len(calls) == 1


def test_does_not_retry_not_found():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(404, json={})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await request_json(
                "ensembl",
                "https://rest.ensembl.org/missing",
                client=client,
                settings=_settings(external_max_retries=3),
            )

    with pytest.raises(ProviderNotFound):
        asyncio.run(run())
    assert len(calls) == 1


# --- Circuit breaker ---------------------------------------------------------


def test_circuit_breaker_opens_and_recovers():
    calls = []
    healthy = {"value": False}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if not healthy["value"]:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={"ok": True})

    settings = _settings(
        external_max_retries=0,
        circuit_breaker_failure_threshold=2,
        circuit_breaker_recovery_timeout=0.05,
    )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            for _ in range(2):
                with pytest.raises(ProviderUnavailable):
                    await request_json(
                        "ensembl",
                        "https://rest.ensembl.org/x",
                        client=client,
                        settings=settings,
                    )
            calls_before = len(calls)
            with pytest.raises(ProviderCircuitOpen):
                await request_json(
                    "ensembl",
                    "https://rest.ensembl.org/x",
                    client=client,
                    settings=settings,
                )
            assert len(calls) == calls_before

            healthy["value"] = True
            await asyncio.sleep(0.06)
            result = await request_json(
                "ensembl",
                "https://rest.ensembl.org/x",
                client=client,
                settings=settings,
            )
            assert result == {"ok": True}
            assert provider_snapshot("ensembl")["circuit"]["state"] == "closed"

    asyncio.run(run())


def test_circuit_failure_is_isolated_per_provider():
    def handler(request: httpx.Request) -> httpx.Response:
        if "rest.ensembl.org" in request.url.host:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={"ok": True})

    settings = _settings(
        external_max_retries=0,
        circuit_breaker_failure_threshold=1,
        circuit_breaker_recovery_timeout=60.0,
    )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(ProviderUnavailable):
                await request_json(
                    "ensembl",
                    "https://rest.ensembl.org/x",
                    client=client,
                    settings=settings,
                )
            with pytest.raises(ProviderCircuitOpen):
                await request_json(
                    "ensembl",
                    "https://rest.ensembl.org/y",
                    client=client,
                    settings=settings,
                )
            result = await request_json(
                "ncbi",
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                client=client,
                settings=settings,
            )
            assert result == {"ok": True}

    asyncio.run(run())


def test_circuit_breaker_class_transitions():
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=10.0)
    assert breaker.state == "closed"
    breaker.record_failure()
    assert breaker.state == "closed"
    breaker.record_failure()
    assert breaker.state == "open"
    assert breaker.before_request() == "open"
    breaker.record_success()
    assert breaker.state == "closed"


# --- Concurrency, deduplication, cancellation -------------------------------


def test_global_concurrency_limit_bounds_requests():
    active = 0
    max_active = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.05)
        active -= 1
        return httpx.Response(200, json={"url": str(request.url)})

    settings = _settings(external_max_concurrency=2)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await asyncio.gather(
                *[
                    request_json(
                        "ensembl",
                        f"https://rest.ensembl.org/item/{index}",
                        client=client,
                        settings=settings,
                    )
                    for index in range(4)
                ]
            )

    results = asyncio.run(run())
    assert len(results) == 4
    assert max_active <= 2
    assert max_active >= 1


def test_identical_inflight_requests_are_shared():
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        await asyncio.sleep(0.05)
        return httpx.Response(200, json={"ok": True})

    settings = _settings()

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await asyncio.gather(
                request_json(
                    "uniprot",
                    "https://rest.uniprot.org/uniprotkb/search",
                    params={"query": "TP53"},
                    client=client,
                    settings=settings,
                ),
                request_json(
                    "uniprot",
                    "https://rest.uniprot.org/uniprotkb/search",
                    params={"query": "TP53"},
                    client=client,
                    settings=settings,
                ),
            )

    first, second = asyncio.run(run())
    assert first == second == {"ok": True}
    assert len(calls) == 1


def test_cancelled_request_releases_connection_and_records_metric():
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            await asyncio.sleep(5)
        return httpx.Response(200, json={"ok": True})

    settings = _settings()

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            task = asyncio.create_task(
                request_json(
                    "ensembl",
                    "https://rest.ensembl.org/slow",
                    client=client,
                    settings=settings,
                )
            )
            await asyncio.sleep(0.02)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert provider_snapshot("ensembl")["cancellations"] == 1
            result = await request_json(
                "ensembl",
                "https://rest.ensembl.org/slow",
                client=client,
                settings=settings,
            )
            assert result == {"ok": True}

    asyncio.run(run())


# --- POST support ------------------------------------------------------------


def test_post_json_sends_body():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["body"] = request.content
        return httpx.Response(200, json={"created": True})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await post_json(
                "ncbi",
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/epost.fcgi",
                json_body={"db": "gene", "id": "7157"},
                client=client,
                settings=_settings(),
            )

    assert asyncio.run(run()) == {"created": True}
    assert captured["method"] == "POST"
    assert b"7157" in captured["body"]


# --- Request tracing middleware ---------------------------------------------


def test_request_id_header_is_returned_and_logged(fresh_app, capsys):
    with TestClient(fresh_app) as client:
        response = client.get("/health", headers={"X-Request-ID": "req-abc-123"})
        generated = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "req-abc-123"
    assert generated.headers["x-request-id"]
    assert generated.headers["x-request-id"] != "req-abc-123"
    log_text = capsys.readouterr().out
    assert "request_id=req-abc-123" in log_text
    assert "duration_ms=" in log_text


def test_invalid_request_id_header_is_replaced(fresh_app):
    with TestClient(fresh_app) as client:
        response = client.get(
            "/health", headers={"X-Request-ID": "bad id / secret"}
        )
    assert response.status_code == 200
    assert "secret" not in response.headers["x-request-id"]
    assert clean_request_id("bad id") is None
    assert clean_request_id("good-id_1.2") == "good-id_1.2"


def test_health_providers_endpoint_reports_metrics_and_live_status(
    fresh_app, monkeypatch
):
    async def ok_check(**kwargs):
        return True

    async def failed_check(**kwargs):
        raise ProviderTimeout("down")

    monkeypatch.setattr(ensembl, "check_availability", ok_check)
    monkeypatch.setattr(ncbi, "check_availability", failed_check)
    monkeypatch.setattr(uniprot, "check_availability", ok_check)
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/health/providers?check=true")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    providers = {item["provider"]: item for item in body["data"]["providers"]}
    assert set(providers) == {"ensembl", "ncbi", "uniprot"}
    assert providers["ensembl"]["available"] is True
    assert providers["ncbi"]["available"] is False
    assert providers["uniprot"]["available"] is True
    assert providers["ensembl"]["circuit"] == "closed"


def test_health_providers_endpoint_without_live_check(fresh_app):
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/health/providers")
    assert response.status_code == 200
    providers = response.json()["data"]["providers"]
    assert len(providers) == 3
    assert all(item["available"] is None for item in providers)


# --- Async database cancellation -------------------------------------------


def test_transaction_rolls_back_on_cancellation():
    class FakeSession:
        def __init__(self):
            self.rolled_back = False

        async def commit(self):
            pass

        async def rollback(self):
            self.rolled_back = True

    async def run():
        session = FakeSession()
        with pytest.raises(asyncio.CancelledError):
            async with transaction(session):
                raise asyncio.CancelledError()
        return session

    session = asyncio.run(run())
    assert session.rolled_back is True


# --- Background task preparation -------------------------------------------


def test_background_manager_runs_and_tracks_tasks():
    async def run():
        manager = BackgroundTaskManager(max_concurrent=1)
        order = []

        async def job(value):
            await asyncio.sleep(0.02)
            order.append(value)
            return value

        first = manager.submit("one", lambda: job(1))
        second = manager.submit("two", lambda: job(2))
        assert manager.pending_count == 2
        results = await asyncio.gather(first, second)
        assert results == [1, 2]
        assert order == [1, 2]
        assert manager.pending_count == 0

    asyncio.run(run())


def test_background_manager_shutdown_cancels_pending_tasks():
    async def run():
        manager = BackgroundTaskManager(max_concurrent=1)
        started = asyncio.Event()

        async def slow():
            started.set()
            await asyncio.sleep(5)

        task = manager.submit("slow", slow)
        await started.wait()
        await manager.shutdown(timeout=0.2)
        assert task.cancelled() or task.done()
        assert manager.pending_count == 0

    asyncio.run(run())


def test_background_task_failure_is_logged(caplog):
    async def run():
        manager = BackgroundTaskManager()
        async def boom():
            raise ValueError("internal detail")
        task = manager.submit("boom", boom)
        with pytest.raises(ValueError):
            await task

    with caplog.at_level("ERROR", logger="backend.background"):
        asyncio.run(run())
    assert "Background task failed name=boom" in caplog.text
    assert "ValueError" in caplog.text
    assert "internal detail" not in caplog.text
