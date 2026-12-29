"""Tests for the Pydantic request system and its error handler."""
from typing import Literal

import pytest
from pydantic import Field, ValidationError, field_validator, model_validator

from backend.core.exceptions import pydantic_validation_error_handler
from backend.core.requests import (
    BaseRequest,
    PaginationRequest,
    ShortText,
    validate_request,
)
from backend.core.schemas import ErrorResponse


class CreateItemRequest(BaseRequest):
    name: ShortText
    count: int = 1
    note: str | None = None

    @field_validator("count")
    @classmethod
    def _limit_count(cls, value: int) -> int:
        if value > 10:
            raise ValueError("count must be 10 or less")
        return value


class SecretRequest(BaseRequest):
    password: ShortText


class NoteRequest(BaseRequest):
    title: ShortText
    kind: Literal["research", "clinical"]


class InnerItem(BaseRequest):
    name: ShortText


class BatchRequest(BaseRequest):
    items: list[InnerItem] = Field(min_length=1, max_length=10)


class RangeRequest(BaseRequest):
    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def _check_order(self) -> "RangeRequest":
        if self.end < self.start:
            raise ValueError("end must be greater than or equal to start")
        return self


def _assert_validation_error(response, expected_loc, expected_type=None):
    """Check the 422 envelope and return its error payload."""
    assert response.status_code == 422
    body = response.json()
    assert set(body.keys()) == {"error"}
    error = body["error"]
    assert error["status"] == 422
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "Validation failed"
    assert error["errors"]
    ErrorResponse(**body)
    for item in error["errors"]:
        assert set(item.keys()) == {"loc", "msg", "type"}
    matching = [item for item in error["errors"] if item["loc"] == expected_loc]
    assert matching, error["errors"]
    if expected_type is not None:
        assert matching[0]["type"] == expected_type
    return error


# --- Request model rules ---------------------------------------------------


def test_base_request_rejects_unknown_fields():
    with pytest.raises(ValidationError) as exc_info:
        CreateItemRequest.model_validate({"name": "gene", "unknown": 1})
    error = exc_info.value.errors()[0]
    assert error["loc"] == ("unknown",)
    assert error["type"] == "extra_forbidden"


def test_base_request_strips_spaces_from_text():
    request = CreateItemRequest.model_validate({"name": "  gene  ", "note": " ok "})
    assert request.name == "gene"
    assert request.note == "ok"


@pytest.mark.parametrize("name", ["", "   "])
def test_short_text_rejects_empty_values(name):
    with pytest.raises(ValidationError) as exc_info:
        CreateItemRequest.model_validate({"name": name})
    assert exc_info.value.errors()[0]["loc"] == ("name",)
    assert exc_info.value.errors()[0]["type"] == "string_too_short"


def test_short_text_rejects_long_values():
    with pytest.raises(ValidationError) as exc_info:
        CreateItemRequest.model_validate({"name": "x" * 256})
    assert exc_info.value.errors()[0]["type"] == "string_too_long"


def test_field_validator_rule_is_applied():
    with pytest.raises(ValidationError) as exc_info:
        CreateItemRequest.model_validate({"name": "gene", "count": 11})
    error = exc_info.value.errors()[0]
    assert error["loc"] == ("count",)
    assert error["msg"] == "Value error, count must be 10 or less"


def test_pagination_defaults_and_limits():
    page = PaginationRequest()
    assert page.limit == 20
    assert page.offset == 0
    assert PaginationRequest(limit=100, offset=5).limit == 100
    for data in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
        with pytest.raises(ValidationError):
            PaginationRequest.model_validate(data)


def test_literal_field_rejects_unsupported_value():
    with pytest.raises(ValidationError) as exc_info:
        NoteRequest.model_validate({"title": "note", "kind": "other"})
    error = exc_info.value.errors()[0]
    assert error["loc"] == ("kind",)
    assert error["type"] == "literal_error"
    assert NoteRequest.model_validate({"title": "note", "kind": "clinical"})


def test_nested_request_accepts_valid_structure():
    request = BatchRequest.model_validate({"items": [{"name": " a "}, {"name": "b"}]})
    assert [item.name for item in request.items] == ["a", "b"]


def test_nested_request_rejects_bad_nested_item():
    with pytest.raises(ValidationError) as exc_info:
        BatchRequest.model_validate({"items": [{"name": "a"}, {"name": ""}]})
    error = exc_info.value.errors()[0]
    assert error["loc"] == ("items", 1, "name")
    assert error["type"] == "string_too_short"


def test_nested_request_rejects_wrong_item_type():
    with pytest.raises(ValidationError) as exc_info:
        BatchRequest.model_validate({"items": "not-a-list"})
    assert exc_info.value.errors()[0]["loc"] == ("items",)


def test_nested_request_requires_at_least_one_item():
    with pytest.raises(ValidationError) as exc_info:
        BatchRequest.model_validate({"items": []})
    assert exc_info.value.errors()[0]["type"] == "too_short"


def test_model_validator_checks_related_fields():
    assert RangeRequest(start=1, end=3).end == 3
    with pytest.raises(ValidationError) as exc_info:
        RangeRequest.model_validate({"start": 5, "end": 2})
    assert exc_info.value.errors()[0]["loc"] == ()
    assert "end must be greater than or equal to start" in exc_info.value.errors()[0]["msg"]


def test_invalid_nested_body_returns_422_envelope(fresh_app, fresh_client):
    @fresh_app.post("/batch")
    async def create_batch(payload: BatchRequest):
        return payload.model_dump()

    response = fresh_client.post(" /batch".strip(), json={"items": [{"name": "ok"}, {}]})
    _assert_validation_error(response, ["body", "items", 1, "name"], "missing")


def test_unsupported_literal_body_returns_422_envelope(fresh_app, fresh_client):
    @fresh_app.post("/notes")
    async def create_note(payload: NoteRequest):
        return payload.model_dump()

    response = fresh_client.post(
        "/notes", json={"title": "note", "kind": "other"}
    )
    _assert_validation_error(response, ["body", "kind"], "literal_error")


def test_valid_nested_body_is_accepted(fresh_app, fresh_client):
    @fresh_app.post("/batch")
    async def create_batch(payload: BatchRequest):
        return {"count": len(payload.items)}

    response = fresh_client.post(
        "/batch", json={"items": [{"name": " a "}, {"name": "b"}]}
    )
    assert response.status_code == 200
    assert response.json() == {"count": 2}


def test_validate_request_returns_model_instance():
    request = validate_request(CreateItemRequest, {"name": "gene", "count": 2})
    assert isinstance(request, CreateItemRequest)
    assert request.name == "gene"
    assert request.count == 2


# --- Request body error handler --------------------------------------------


def test_valid_request_body_is_accepted(fresh_app, fresh_client):
    @fresh_app.post("/items")
    async def create_item(payload: CreateItemRequest):
        return {"name": payload.name, "count": payload.count}

    response = fresh_client.post("/items", json={"name": " gene ", "count": 3})
    assert response.status_code == 200
    assert response.json() == {"name": "gene", "count": 3}


def test_missing_field_returns_422_envelope(fresh_app, fresh_client):
    @fresh_app.post("/items")
    async def create_item(payload: CreateItemRequest):
        return payload.model_dump()

    error = _assert_validation_error(
        fresh_client.post("/items", json={"count": 2}),
        ["body", "name"],
        "missing",
    )
    assert "input" not in error
    assert "ctx" not in error


def test_unknown_field_returns_422_envelope(fresh_app, fresh_client):
    @fresh_app.post("/items")
    async def create_item(payload: CreateItemRequest):
        return payload.model_dump()

    _assert_validation_error(
        fresh_client.post("/items", json={"name": "gene", "extra": True}),
        ["body", "extra"],
        "extra_forbidden",
    )


def test_wrong_type_returns_422_envelope(fresh_app, fresh_client):
    @fresh_app.post("/items")
    async def create_item(payload: CreateItemRequest):
        return payload.model_dump()

    _assert_validation_error(
        fresh_client.post("/items", json={"name": "gene", "count": "many"}),
        ["body", "count"],
        "int_parsing",
    )


def test_field_rule_error_returns_422_envelope(fresh_app, fresh_client):
    @fresh_app.post("/items")
    async def create_item(payload: CreateItemRequest):
        return payload.model_dump()

    error = _assert_validation_error(
        fresh_client.post("/items", json={"name": "gene", "count": 11}),
        ["body", "count"],
        "value_error",
    )
    assert error["errors"][0]["msg"] == "Value error, count must be 10 or less"


def test_invalid_json_body_returns_422_envelope(fresh_app, fresh_client):
    @fresh_app.post("/items")
    async def create_item(payload: CreateItemRequest):
        return payload.model_dump()

    response = fresh_client.post(
        "/items", content="{bad", headers={"content-type": "application/json"}
    )
    error = _assert_validation_error(response, ["body", "1"], "json_invalid")
    assert "{bad" not in str(error)


def test_validation_error_does_not_echo_password(fresh_app, fresh_client):
    @fresh_app.post("/login")
    async def login(payload: SecretRequest):
        return {"ok": True}

    response = fresh_client.post("/login", json={"password": ["super-secret"]})
    assert response.status_code == 422
    assert "super-secret" not in response.text
    error = _assert_validation_error(
        response, ["body", "password"], "string_type"
    )
    assert "input" not in error["errors"][0]


def test_pydantic_validation_error_in_route_returns_422(fresh_app, fresh_client):
    @fresh_app.post("/manual")
    async def manual(data: dict):
        request = validate_request(CreateItemRequest, data)
        return request.model_dump()

    response = fresh_client.post("/manual", json={"name": "gene", "unknown": 1})
    assert "gene" not in response.text
    _assert_validation_error(response, ["unknown"], "extra_forbidden")


def test_pydantic_validation_error_handler_returns_422_envelope():
    from starlette.requests import Request

    try:
        SecretRequest.model_validate({})
    except ValidationError as exc:
        request = Request({"type": "http", "method": "POST", "path": "/login"})
        response = pydantic_validation_error_handler(request, exc)

    assert response.status_code == 422
    body = response.body.decode()
    assert "secret" not in body
    assert '"type":"missing"' in body.replace(" ", "")


def test_pydantic_handler_is_registered(fresh_app):
    assert fresh_app.exception_handlers.get(ValidationError) is (
        pydantic_validation_error_handler
    )
