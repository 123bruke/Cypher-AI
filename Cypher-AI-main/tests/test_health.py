"""Tests for health endpoints."""
from backend.core.schemas import HealthResponse


def test_root_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "Cypher-AI"
    assert body["version"] == "1.0.0"


def test_v1_health_ok(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"


def test_health_matches_schema(client):
    body = client.get("/health").json()
    parsed = HealthResponse(**body)
    assert parsed.status == "ok"
