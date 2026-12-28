"""Tests for API routing and versioning."""
from backend.core.schemas import BaseResponse


def test_v1_root_route(client):
    response = client.get("/api/v1/")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert "message" in body["data"]


def test_v1_info_route(client):
    response = client.get("/api/v1/info")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["version"] == "v1"


def test_base_response_contract(client):
    body = client.get("/api/v1/info").json()
    parsed = BaseResponse(**body)
    assert parsed.success is True


def test_v1_routes_not_mounted_without_prefix(client):
    response = client.get("/info")
    assert response.status_code == 404
