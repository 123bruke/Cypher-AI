"""Tests for application initialization."""
from fastapi import FastAPI

from backend.app.main import app, create_application
from backend.core.config import API_V1_STR


def test_create_application_returns_fastapi():
    application = create_application()
    assert isinstance(application, FastAPI)


def test_application_metadata_from_settings():
    application = create_application()
    assert application.title == "Cypher-AI"
    assert application.version == "1.0.0"


def test_application_registers_expected_routes():
    application = create_application()
    paths = {route.path for route in application.routes}
    assert "/health" in paths
    assert API_V1_STR in paths or f"{API_V1_STR}/" in paths
    assert f"{API_V1_STR}/info" in paths
    assert f"{API_V1_STR}/health" in paths


def test_docs_routes_configured():
    application = create_application()
    assert application.docs_url == "/docs"
    assert application.openapi_url == "/openapi.json"


def test_module_level_app_is_ready():
    assert isinstance(app, FastAPI)
