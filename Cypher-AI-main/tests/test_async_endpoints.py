"""Tests for asynchronous endpoints, external providers, and async DB use."""
import asyncio
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import delete
from starlette.testclient import TestClient

from backend.app.main import create_application
from backend.core import http_client as http_client_module
from backend.core.database import get_db
from backend.core.database.engine import create_engine_from_settings
from backend.core.exceptions import ExternalServiceException, ExternalTimeoutException
from backend.core.schemas import ErrorResponse
from backend.core.settings import get_settings
from backend.models import GeneLookup
from backend.services.genes import get_gene_overview
from backend.services.providers import ensembl, ncbi, uniprot
from backend.core.reliability import reset_reliability_state
from backend.services.providers.base import (
    ProviderNotFound,
    ProviderTimeout,
    ProviderUnavailable,
    RateLimiter,
    reset_transport_state,
)


@pytest.fixture(autouse=True)
def _reset_provider_state():
    reset_reliability_state()
    reset_transport_state()
    yield
    reset_reliability_state()
    reset_transport_state()


class FakeSession:
    """Async session stand-in that records lifecycle calls."""

    def __init__(self, records=None) -> None:
        self.added = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self.executed = None
        self.records = records or []

    def add(self, obj) -> None:
        self.added.append(obj)

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def close(self) -> None:
        self.closed = True

    async def execute(self, statement):
        self.executed = statement
        records = self.records

        class Result:
            def scalars(self):
                return self

            def all(self):
                return records

        return Result()


def _override_db(session):
    async def override():
        yield session

    return override


def _ok_ensembl(value):
    return {
        "id": "ENSG00000141510",
        "symbol": "TP53",
        "name": "tumor protein p53",
        "biotype": "protein_coding",
        "species": "homo_sapiens",
        "chromosome": "17",
        "start": 7661779,
        "end": 7687550,
        "strand": -1,
    }


def _ok_ncbi(value):
    return {
        "gene_id": "7157",
        "symbol": "TP53",
        "name": "tumor protein p53",
        "organism": "Homo sapiens",
        "chromosome": "17",
        "map_location": "17p13.1",
    }


def _ok_uniprot(value):
    return {
        "accession": "P04637",
        "entry_id": "P53_HUMAN",
        "protein_name": "Cellular tumor antigen p53",
        "genes": ["TP53"],
        "organism": "Homo sapiens",
        "length": 393,
    }


def _patch_all_ok(monkeypatch):
    async def ensembl_ok(value, **kwargs):
        return _ok_ensembl(value)

    async def ncbi_ok(value, **kwargs):
        return _ok_ncbi(value)

    async def uniprot_ok(value, **kwargs):
        return _ok_uniprot(value)

    monkeypatch.setattr(ensembl, "fetch_gene", ensembl_ok)
    monkeypatch.setattr(ncbi, "fetch_gene", ncbi_ok)
    monkeypatch.setattr(uniprot, "fetch_gene", uniprot_ok)


def _assert_error(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body.keys()) == {"error"}
    assert body["error"]["status"] == status
    assert body["error"]["code"] == code
    ErrorResponse(**body)
    return body["error"]


# --- Async endpoint success and partial failures ---------------------------


def test_gene_endpoint_returns_provider_data(fresh_app, monkeypatch):
    _patch_all_ok(monkeypatch)
    db = FakeSession()
    fresh_app.dependency_overrides[get_db] = _override_db(db)
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/TP53")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["gene_id"] == "TP53"
    assert data["partial"] is False
    assert data["ensembl"]["status"] == "ok"
    assert data["ensembl"]["data"]["id"] == "ENSG00000141510"
    assert data["ncbi"]["data"]["gene_id"] == "7157"
    assert data["uniprot"]["data"]["accession"] == "P04637"
    # The async DB session commits one lookup record.
    assert db.commits == 1
    assert len(db.added) == 1
    assert isinstance(db.added[0], GeneLookup)


def test_gene_endpoint_keeps_partial_results_when_provider_fails(
    fresh_app, monkeypatch
):
    async def ensembl_ok(value, **kwargs):
        return _ok_ensembl(value)

    async def ncbi_fail(value, **kwargs):
        raise ProviderUnavailable("down")

    async def uniprot_fail(value, **kwargs):
        raise ProviderTimeout("slow")

    monkeypatch.setattr(ensembl, "fetch_gene", ensembl_ok)
    monkeypatch.setattr(ncbi, "fetch_gene", ncbi_fail)
    monkeypatch.setattr(uniprot, "fetch_gene", uniprot_fail)
    db = FakeSession()
    fresh_app.dependency_overrides[get_db] = _override_db(db)
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/TP53")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["partial"] is True
    assert data["ensembl"]["status"] == "ok"
    assert data["ncbi"]["status"] == "unavailable"
    assert data["uniprot"]["status"] == "timeout"
    assert "down" not in response.text
    assert "slow" not in response.text


def test_gene_endpoint_all_providers_timeout_returns_504(fresh_app, monkeypatch):
    async def timeout(value, **kwargs):
        raise ProviderTimeout("internal timeout details")

    for module in (ensembl, ncbi, uniprot):
        monkeypatch.setattr(module, "fetch_gene", timeout)
    fresh_app.dependency_overrides[get_db] = _override_db(FakeSession())
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/TP53")
    error = _assert_error(response, 504, "EXTERNAL_TIMEOUT")
    assert error["message"] == "External providers timed out"
    assert "internal timeout details" not in response.text


def test_gene_endpoint_all_providers_unavailable_returns_502(
    fresh_app, monkeypatch
):
    async def unavailable(value, **kwargs):
        raise ProviderUnavailable("postgresql://secret@host/db")

    for module in (ensembl, ncbi, uniprot):
        monkeypatch.setattr(module, "fetch_gene", unavailable)
    fresh_app.dependency_overrides[get_db] = _override_db(FakeSession())
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/TP53")
    error = _assert_error(response, 502, "EXTERNAL_SERVICE_ERROR")
    assert error["message"] == "External providers are unavailable"
    assert "secret" not in response.text
    assert "postgresql://" not in response.text


def test_gene_endpoint_not_found_returns_404(fresh_app, monkeypatch):
    async def not_found(value, **kwargs):
        raise ProviderNotFound("missing")

    for module in (ensembl, ncbi, uniprot):
        monkeypatch.setattr(module, "fetch_gene", not_found)
    fresh_app.dependency_overrides[get_db] = _override_db(FakeSession())
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/TP53")
    error = _assert_error(response, 404, "NOT_FOUND")
    assert error["message"] == "Gene not found"


def test_numeric_gene_id_queries_only_ncbi(fresh_app, monkeypatch):
    calls = []

    async def fake_ensembl(value, **kwargs):
        calls.append("ensembl")
        return _ok_ensembl(value)

    async def fake_ncbi(value, **kwargs):
        calls.append("ncbi")
        return _ok_ncbi(value)

    async def fake_uniprot(value, **kwargs):
        calls.append("uniprot")
        return _ok_uniprot(value)

    monkeypatch.setattr(ensembl, "fetch_gene", fake_ensembl)
    monkeypatch.setattr(ncbi, "fetch_gene", fake_ncbi)
    monkeypatch.setattr(uniprot, "fetch_gene", fake_uniprot)
    fresh_app.dependency_overrides[get_db] = _override_db(FakeSession())
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/7157")
    assert response.status_code == 200
    data = response.json()["data"]
    assert calls == ["ncbi"]
    assert data["ensembl"]["status"] == "skipped"
    assert data["uniprot"]["status"] == "skipped"
    assert data["ncbi"]["status"] == "ok"


def test_invalid_gene_id_returns_422_envelope(fresh_app):
    fresh_app.dependency_overrides[get_db] = _override_db(FakeSession())
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/bad%20id")
    _assert_error(response, 422, "VALIDATION_ERROR")


# --- Concurrency and timeouts ----------------------------------------------


def test_provider_requests_run_concurrently(monkeypatch):
    async def slow_ensembl(value, **kwargs):
        await asyncio.sleep(0.2)
        return _ok_ensembl(value)

    async def slow_ncbi(value, **kwargs):
        await asyncio.sleep(0.2)
        return _ok_ncbi(value)

    async def slow_uniprot(value, **kwargs):
        await asyncio.sleep(0.2)
        return _ok_uniprot(value)

    monkeypatch.setattr(ensembl, "fetch_gene", slow_ensembl)
    monkeypatch.setattr(ncbi, "fetch_gene", slow_ncbi)
    monkeypatch.setattr(uniprot, "fetch_gene", slow_uniprot)

    start = time.perf_counter()
    response = asyncio.run(get_gene_overview("TP53"))
    elapsed = time.perf_counter() - start

    assert response.data.partial is False
    # Sequential would take at least 0.6 s; concurrent is about 0.2 s.
    assert elapsed < 0.5


def test_concurrency_limit_is_respected(monkeypatch):
    active = 0
    max_active = 0

    async def tracked(value, **kwargs):
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.05)
        active -= 1
        return _ok_ensembl(value)

    for module in (ensembl, ncbi, uniprot):
        monkeypatch.setattr(module, "fetch_gene", tracked)
    settings = get_settings().model_copy(update={"external_max_concurrency": 1})
    asyncio.run(get_gene_overview("TP53", settings=settings))
    assert max_active == 1


def test_rate_limiter_enforces_minimum_interval():
    async def run() -> None:
        limiter = RateLimiter(0.05)
        start = time.perf_counter()
        await limiter.acquire()
        await limiter.acquire()
        elapsed = time.perf_counter() - start
        assert elapsed >= 0.045

    asyncio.run(run())


def test_provider_timeout_maps_to_provider_timeout():
    transport = httpx.MockTransport(
        lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("slow"))
    )
    settings = get_settings().model_copy(
        update={
            "ensembl_min_interval": 0.0,
            "external_request_timeout": 0.1,
            "external_max_retries": 0,
        }
    )

    async def run():
        async with httpx.AsyncClient(transport=transport) as client:
            await ensembl.fetch_gene("TP53", client=client, settings=settings)

    with pytest.raises(ProviderTimeout):
        asyncio.run(run())


# --- Shared HTTP client reuse and real JSON parsing ------------------------


def test_providers_use_shared_http_client(monkeypatch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if "rest.ensembl.org" in request.url.host:
            return httpx.Response(
                200,
                json={
                    "id": "ENSG00000141510",
                    "display_name": "TP53",
                    "description": "tumor protein p53",
                    "biotype": "protein_coding",
                    "species": "homo_sapiens",
                    "seq_region_name": "17",
                    "start": 7661779,
                    "end": 7687550,
                    "strand": -1,
                },
            )
        if "esearch" in request.url.path:
            return httpx.Response(200, json={"esearchresult": {"idlist": ["7157"]}})
        if "esummary" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "result": {
                        "7157": {
                            "uid": "7157",
                            "name": "TP53",
                            "description": "tumor protein p53",
                            "organism": {"scientificname": "Homo sapiens"},
                            "chromosome": "17",
                            "maplocation": "17p13.1",
                        }
                    }
                },
            )
        if "rest.uniprot.org" in request.url.host:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "primaryAccession": "P04637",
                            "uniProtkbId": "P53_HUMAN",
                            "proteinDescription": {
                                "recommendedName": {
                                    "fullName": {
                                        "value": "Cellular tumor antigen p53"
                                    }
                                }
                            },
                            "genes": [{"geneName": {"value": "TP53"}}],
                            "organism": {"scientificName": "Homo sapiens"},
                            "sequence": {"length": 393},
                        }
                    ]
                },
            )
        return httpx.Response(404, json={})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(http_client_module, "_http_client", mock_client)
    monkeypatch.setattr(
        http_client_module,
        "create_http_client",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("duplicate client")),
    )
    settings = get_settings().model_copy(
        update={
            "ensembl_min_interval": 0.0,
            "ncbi_min_interval": 0.0,
            "uniprot_min_interval": 0.0,
        }
    )
    response = asyncio.run(get_gene_overview("TP53", settings=settings))
    asyncio.run(mock_client.aclose())

    assert response.data.partial is False
    assert response.data.ensembl.data["symbol"] == "TP53"
    assert response.data.ncbi.data["gene_id"] == "7157"
    assert response.data.uniprot.data["accession"] == "P04637"
    hosts = {url.split("/")[2] for url in seen}
    assert hosts == {"rest.ensembl.org", "eutils.ncbi.nlm.nih.gov", "rest.uniprot.org"}


def test_provider_http_errors_map_to_safe_results():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "secret upstream detail"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await ensembl.fetch_gene(
                "TP53",
                client=client,
                settings=get_settings().model_copy(
                    update={"ensembl_min_interval": 0.0, "external_max_retries": 0}
                ),
            )

    with pytest.raises(ProviderUnavailable) as exc_info:
        asyncio.run(run())
    assert "secret" not in str(exc_info.value)


# --- Protein endpoint ------------------------------------------------------


def test_protein_endpoint_returns_record(fresh_app, monkeypatch):
    async def ok(accession, **kwargs):
        return _ok_uniprot(accession)

    monkeypatch.setattr(uniprot, "fetch_protein", ok)
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/proteins/P04637")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["accession"] == "P04637"
    assert body["data"]["genes"] == ["TP53"]


def test_protein_endpoint_not_found_returns_404(fresh_app, monkeypatch):
    async def missing(accession, **kwargs):
        raise ProviderNotFound("missing")

    monkeypatch.setattr(uniprot, "fetch_protein", missing)
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/proteins/XXXXXX")
    _assert_error(response, 404, "NOT_FOUND")


# --- Async database operations --------------------------------------------


def test_gene_history_uses_async_session(fresh_app):
    record = SimpleNamespace(
        gene_id="TP53",
        status_summary="ensembl:ok,ncbi:ok,uniprot:ok",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    db = FakeSession(records=[record])
    fresh_app.dependency_overrides[get_db] = _override_db(db)
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/TP53/history")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["gene_id"] == "TP53"
    assert data["items"][0]["status_summary"] == "ensembl:ok,ncbi:ok,uniprot:ok"
    assert db.executed is not None


def test_gene_endpoint_survives_database_failure(fresh_app, monkeypatch):
    _patch_all_ok(monkeypatch)

    class FailingSession(FakeSession):
        async def commit(self) -> None:
            raise RuntimeError("database connection failed: secret-dsn")

    db = FailingSession()
    fresh_app.dependency_overrides[get_db] = _override_db(db)
    with TestClient(fresh_app) as client:
        response = client.get("/api/v1/genes/TP53")
    assert response.status_code == 200
    assert response.json()["data"]["ensembl"]["status"] == "ok"
    assert "secret-dsn" not in response.text
    assert db.rollbacks == 1


def test_gene_lookup_persists_and_reads_with_real_database(
    test_db_env, monkeypatch
):
    _patch_all_ok(monkeypatch)
    app = create_application()
    with TestClient(app) as client:
        lookup = client.get("/api/v1/genes/TP53")
        history = client.get("/api/v1/genes/TP53/history")
    assert lookup.status_code == 200
    assert history.status_code == 200
    items = history.json()["data"]["items"]
    assert any(
        item["status_summary"] == "ensembl:ok,ncbi:ok,uniprot:ok" for item in items
    )

    async def cleanup() -> None:
        engine = create_engine_from_settings(get_settings())
        try:
            async with engine.begin() as conn:
                await conn.execute(delete(GeneLookup).where(GeneLookup.gene_id == "TP53"))
        finally:
            await engine.dispose()

    asyncio.run(cleanup())


def test_external_exceptions_are_api_exceptions():
    assert ExternalTimeoutException().status_code == 504
    assert ExternalServiceException().status_code == 502
