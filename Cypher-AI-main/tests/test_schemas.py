"""Tests for the schema architecture and response validation."""
import pytest
from pydantic import ValidationError
from starlette.testclient import TestClient

from backend.core.schemas import (
    APIInfoData,
    APIInfoResponse,
    APIRootResponse,
    BaseRequest,
    BaseResponse,
    BaseSchema,
    ErrorDetail,
    ErrorResponse,
    HealthResponse,
    MessageData,
    PaginationMeta,
    ReadinessResponse,
)
from backend.core.settings import get_settings
from backend.services.system import build_api_info, build_api_root, build_health


class InternalRecord(BaseSchema):
    identifier: str
    status: str


# --- Shared base schema ----------------------------------------------------


def test_base_schema_rejects_unknown_fields():
    class Simple(BaseSchema):
        name: str

    with pytest.raises(ValidationError) as exc_info:
        Simple.model_validate({"name": "x", "extra": 1})
    assert exc_info.value.errors()[0]["type"] == "extra_forbidden"


def test_base_schema_strips_text_and_serializes():
    record = InternalRecord.model_validate({"identifier": " id-1 ", "status": " ok "})
    assert record.model_dump() == {"identifier": "id-1", "status": "ok"}
    assert record.model_dump_json() == '{"identifier":"id-1","status":"ok"}'


def test_base_request_is_a_base_schema():
    assert issubclass(BaseRequest, BaseSchema)


# --- Common schemas --------------------------------------------------------


def test_pagination_meta_accepts_valid_values():
    meta = PaginationMeta(total=0, limit=1, offset=0)
    assert meta.total == 0
    assert PaginationMeta(total=50, limit=100, offset=10).limit == 100


@pytest.mark.parametrize(
    "data",
    [
        {"total": -1, "limit": 20, "offset": 0},
        {"total": 5, "limit": 0, "offset": 0},
        {"total": 5, "limit": 101, "offset": 0},
        {"total": 5, "limit": 20, "offset": -1},
        {"total": 5, "limit": 20},
    ],
)
def test_pagination_meta_rejects_invalid_values(data):
    with pytest.raises(ValidationError):
        PaginationMeta.model_validate(data)


# --- Response schemas ------------------------------------------------------


def test_base_response_defaults_and_serialization():
    response = BaseResponse()
    assert response.model_dump() == {"success": True, "data": None}
    assert BaseResponse(data={"key": "value"}).model_dump() == {
        "success": True,
        "data": {"key": "value"},
    }


def test_api_root_response_requires_nested_data():
    response = APIRootResponse(data=MessageData(message="Cypher-AI API v1"))
    assert response.model_dump() == {
        "success": True,
        "data": {"message": "Cypher-AI API v1"},
    }
    with pytest.raises(ValidationError):
        APIRootResponse.model_validate({"success": True})
    with pytest.raises(ValidationError):
        APIRootResponse.model_validate({"success": True, "data": {"message": 5}})


def test_api_info_response_matches_declared_structure():
    response = APIInfoResponse(data=APIInfoData(version="v1", status="operational"))
    assert response.model_dump() == {
        "success": True,
        "data": {"version": "v1", "status": "operational"},
    }
    with pytest.raises(ValidationError):
        APIInfoData.model_validate({"version": "v1"})


def test_health_and_readiness_responses_validate_types():
    health = HealthResponse(status="ok", app="Cypher-AI", version="1.0.0")
    assert health.model_dump() == {
        "status": "ok",
        "app": "Cypher-AI",
        "version": "1.0.0",
    }
    with pytest.raises(ValidationError):
        HealthResponse.model_validate({"status": 5})
    with pytest.raises(ValidationError):
        HealthResponse.model_validate({"status": "ok", "secret": "value"})
    assert ReadinessResponse().model_dump() == {
        "status": "ready",
        "database": "connected",
    }
    with pytest.raises(ValidationError):
        ReadinessResponse.model_validate({"status": "ready", "database": 1})


def test_error_response_uses_nested_error_detail():
    body = {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "Validation failed",
            "status": 422,
            "errors": [{"loc": ["body", "name"], "msg": "Field required", "type": "missing"}],
        }
    }
    parsed = ErrorResponse.model_validate(body)
    assert parsed.error.status == 422
    assert parsed.model_dump() == body
    with pytest.raises(ValidationError):
        ErrorResponse.model_validate({"error": {"code": "X", "message": "Y"}})
    with pytest.raises(ValidationError):
        ErrorDetail.model_validate({"code": "X", "message": "Y", "status": "bad"})


# --- Services return schema objects ---------------------------------------


def test_service_builders_return_response_schemas():
    settings = get_settings()
    assert isinstance(build_api_root(), APIRootResponse)
    assert isinstance(build_api_info(), APIInfoResponse)
    assert isinstance(build_health(settings), HealthResponse)


# --- Existing endpoints return their declared schemas ----------------------


@pytest.mark.parametrize(
    "path, model",
    [
        ("/health", HealthResponse),
        ("/api/v1/health", HealthResponse),
        ("/api/v1/", APIRootResponse),
        ("/api/v1/info", APIInfoResponse),
    ],
)
def test_existing_endpoints_match_response_models(client, path, model):
    response = client.get(path)
    assert response.status_code == 200
    parsed = model.model_validate(response.json())
    assert parsed.model_dump() == response.json()


def test_openapi_lists_endpoint_response_schemas(client):
    schema = client.get("/openapi.json").json()
    schemas = schema["components"]["schemas"]
    for name in (
        "HealthResponse",
        "ReadinessResponse",
        "APIRootResponse",
        "APIInfoResponse",
    ):
        assert name in schemas
    info_response = schema["paths"]["/api/v1/info"]["get"]["responses"]["200"]
    content = info_response["content"]["application/json"]
    assert content["schema"]["$ref"].endswith("/APIInfoResponse")


# --- Response validation failures are safe and logged ----------------------


def _client_log(capsys) -> str:
    """Return the application log text written by one test client call."""
    return capsys.readouterr().out


def test_unexpected_internal_field_returns_safe_500_and_logs(fresh_app, capsys):
    @fresh_app.get("/leaky", response_model=HealthResponse)
    async def leaky():
        return {
            "status": "ok",
            "app": "Cypher-AI",
            "version": "1.0.0",
            "db_password": "super-secret-password",
        }

    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        response = client.get("/leaky")
    log_text = _client_log(capsys)
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["status"] == 500
    assert "super-secret-password" not in response.text
    assert "Response validation failed on GET /leaky" in log_text
    assert "extra_forbidden" in log_text
    assert "super-secret-password" not in log_text


def test_wrong_response_type_returns_safe_500_and_logs(fresh_app, capsys):
    @fresh_app.get("/bad-ready", response_model=ReadinessResponse)
    async def bad_ready():
        return {"status": "ready", "database": 123}

    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        response = client.get("/bad-ready")
    log_text = _client_log(capsys)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "123" not in response.text
    assert "Response validation failed on GET /bad-ready" in log_text
    assert "database" in log_text


def test_missing_response_field_returns_safe_500(fresh_app):
    @fresh_app.get("/missing-data", response_model=APIRootResponse)
    async def missing_data():
        return {"success": True}

    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        response = client.get("/missing-data")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["message"] == "Internal server error"
