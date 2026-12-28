"""Tests for exception handling and consistent error responses."""
from fastapi import HTTPException
from pydantic import BaseModel

from backend.core.exceptions import (
    ApiException,
    BadRequestException,
    NotFoundException,
)


class Item(BaseModel):
    name: str
    count: int


def test_404_has_standard_error_shape(client):
    response = client.get("/no-such-route")
    assert response.status_code == 404
    body = response.json()
    assert "error" in body
    assert body["error"]["status"] == 404
    assert body["error"]["code"] == "HTTP_ERROR"


def test_custom_not_found_exception_handler(fresh_app, fresh_client):
    @fresh_app.get("/raise-not-found")
    async def raise_nf():
        raise NotFoundException("Item missing")

    response = fresh_client.get("/raise-not-found")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["message"] == "Item missing"


def test_custom_bad_request_exception_handler(fresh_app, fresh_client):
    @fresh_app.get("/raise-bad")
    async def raise_bad():
        raise BadRequestException("Bad input")

    response = fresh_client.get("/raise-bad")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BAD_REQUEST"


def test_http_exception_handler(fresh_app, fresh_client):
    @fresh_app.get("/raise-http")
    async def raise_http():
        raise HTTPException(status_code=403, detail="Nope")

    response = fresh_client.get("/raise-http")
    assert response.status_code == 403
    body = response.json()
    assert body["error"]["message"] == "Nope"


def test_validation_error_envelope(fresh_app, fresh_client):
    @fresh_app.post("/validate")
    async def validate(item: Item):
        return {"ok": True}

    response = fresh_client.post("/validate", json={"name": "x"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "errors" in body["error"]


def test_generic_unhandled_exception_returns_500(fresh_app):
    from starlette.testclient import TestClient

    @fresh_app.get("/boom")
    async def boom():
        raise RuntimeError("kaboom")

    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        response = client.get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    # Internal details must not leak.
    assert "kaboom" not in body["error"]["message"]
