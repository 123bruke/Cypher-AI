"""Tests for API error handling and the standard error envelope."""
from fastapi import HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.testclient import TestClient

from backend.core.exceptions import (
    ApiException,
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
    ServiceUnavailableException,
    TooManyRequestsException,
    UnauthorizedException,
)
from backend.core.schemas import ErrorResponse


class Item(BaseModel):
    name: str
    count: int


class CheckedItem(BaseModel):
    name: str
    count: int

    @field_validator("count")
    @classmethod
    def _limit_count(cls, value: int) -> int:
        if value > 10:
            raise ValueError("count is too large")
        return value


class OutItem(BaseModel):
    count: int


def _assert_envelope(response, status, code):
    """Check the common error shape and return the error payload."""
    assert response.status_code == status
    body = response.json()
    assert set(body.keys()) == {"error"}
    error = body["error"]
    assert error["status"] == status
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    ErrorResponse(**body)
    return error


# --- HTTP errors -----------------------------------------------------------


def test_404_has_standard_error_shape(client):
    error = _assert_envelope(client.get("/no-such-route"), 404, "NOT_FOUND")
    assert error["message"] == "Not Found"


def test_405_method_not_allowed_has_standard_error_shape(client):
    error = _assert_envelope(client.post("/health"), 405, "METHOD_NOT_ALLOWED")
    assert "errors" not in error


def test_http_exception_handler(fresh_app, fresh_client):
    @fresh_app.get("/raise-http")
    async def raise_http():
        raise HTTPException(status_code=403, detail="Nope")

    error = _assert_envelope(fresh_client.get("/raise-http"), 403, "FORBIDDEN")
    assert error["message"] == "Nope"


def test_unknown_http_status_uses_http_error_code(fresh_app, fresh_client):
    @fresh_app.get("/teapot")
    async def teapot():
        raise HTTPException(status_code=418, detail="Short and stout")

    error = _assert_envelope(fresh_client.get("/teapot"), 418, "HTTP_ERROR")
    assert error["message"] == "Short and stout"


# --- Custom API exceptions -------------------------------------------------


def test_custom_not_found_exception_handler(fresh_app, fresh_client):
    @fresh_app.get("/raise-not-found")
    async def raise_nf():
        raise NotFoundException("Item missing")

    error = _assert_envelope(
        fresh_client.get("/raise-not-found"), 404, "NOT_FOUND"
    )
    assert error["message"] == "Item missing"


def test_custom_bad_request_exception_handler(fresh_app, fresh_client):
    @fresh_app.get("/raise-bad")
    async def raise_bad():
        raise BadRequestException("Bad input")

    error = _assert_envelope(fresh_client.get("/raise-bad"), 400, "BAD_REQUEST")
    assert error["message"] == "Bad input"


def test_error_exception_codes(fresh_app, fresh_client):
    cases = [
        (UnauthorizedException("Login required"), 401, "UNAUTHORIZED"),
        (ForbiddenException("Not allowed"), 403, "FORBIDDEN"),
        (ConflictException("Already exists"), 409, "CONFLICT"),
        (TooManyRequestsException("Slow down"), 429, "TOO_MANY_REQUESTS"),
        (ServiceUnavailableException("Down"), 503, "SERVICE_UNAVAILABLE"),
    ]
    for index, (exception, status, code) in enumerate(cases):
        path = f"/raise-{index}"

        async def handler(exc=exception):
            raise exc

        fresh_app.add_api_route(path, handler)
        error = _assert_envelope(fresh_client.get(path), status, code)
        assert error["message"] == exception.detail


def test_api_exception_keeps_headers_and_custom_code(fresh_app, fresh_client):
    @fresh_app.get("/custom-error")
    async def custom_error():
        raise ApiException(
            status_code=429,
            detail="Rate limit reached",
            error_code="RATE_LIMITED",
            headers={"Retry-After": "60"},
        )

    response = fresh_client.get("/custom-error")
    error = _assert_envelope(response, 429, "RATE_LIMITED")
    assert error["message"] == "Rate limit reached"
    assert response.headers["retry-after"] == "60"


def test_unauthorized_exception_supports_auth_header(fresh_app, fresh_client):
    @fresh_app.get("/private")
    async def private():
        raise UnauthorizedException(
            "Token missing", headers={"WWW-Authenticate": "Bearer"}
        )

    response = fresh_client.get("/private")
    _assert_envelope(response, 401, "UNAUTHORIZED")
    assert response.headers["www-authenticate"] == "Bearer"


# --- Validation errors -----------------------------------------------------


def test_validation_error_envelope(fresh_app, fresh_client):
    @fresh_app.post("/validate")
    async def validate(item: Item):
        return {"ok": True}

    response = fresh_client.post("/validate", json={"name": "x"})
    error = _assert_envelope(response, 422, "VALIDATION_ERROR")
    assert error["message"] == "Validation failed"
    assert error["errors"]
    first = error["errors"][0]
    assert first["loc"] == ["body", "count"]
    assert first["type"] == "missing"
    assert "msg" in first


def test_validation_error_hides_input_and_context(fresh_app, fresh_client):
    @fresh_app.post("/validate-checked")
    async def validate_checked(item: CheckedItem):
        return {"ok": True}

    response = fresh_client.post(
        "/validate-checked", json={"name": "secret-name", "count": 99}
    )
    error = _assert_envelope(response, 422, "VALIDATION_ERROR")
    assert error["errors"]
    for detail in error["errors"]:
        assert set(detail.keys()) == {"loc", "msg", "type"}
    assert "secret-name" not in response.text


# --- Server and database errors -------------------------------------------


def test_generic_unhandled_exception_returns_500(fresh_app):
    @fresh_app.get("/boom")
    async def boom():
        raise RuntimeError("kaboom")

    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        response = client.get("/boom")
    error = _assert_envelope(response, 500, "INTERNAL_ERROR")
    # Internal details must not leak.
    assert "kaboom" not in error["message"]


def test_response_validation_error_returns_500(fresh_app):
    @fresh_app.get("/bad-response", response_model=OutItem)
    async def bad_response():
        return {"count": "not-a-number"}

    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        response = client.get("/bad-response")
    error = _assert_envelope(response, 500, "INTERNAL_ERROR")
    assert "not-a-number" not in response.text


def test_integrity_error_returns_safe_409(fresh_app):
    @fresh_app.post("/duplicate")
    async def duplicate():
        raise IntegrityError(
            "INSERT INTO users VALUES ('secret')",
            {},
            Exception("duplicate key value violates unique constraint"),
        )

    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        response = client.post("/duplicate")
    error = _assert_envelope(response, 409, "CONFLICT")
    assert error["message"] == "The request conflicts with existing data"
    assert "secret" not in response.text
    assert "duplicate key" not in response.text


def test_database_error_returns_safe_503(fresh_app):
    @fresh_app.get("/db-down")
    async def db_down():
        raise OperationalError(
            "SELECT * FROM users", {}, Exception("password=hidden detail")
        )

    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        response = client.get("/db-down")
    error = _assert_envelope(response, 503, "DATABASE_ERROR")
    assert error["message"] == "Database operation failed"
    assert "hidden detail" not in response.text
    assert "SELECT" not in response.text
