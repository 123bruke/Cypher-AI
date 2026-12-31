"""Unit tests for static config and dependency helpers."""
from backend.core.config import API_V1_STR, API_VERSION, DEFAULT_APP_NAME, DEFAULT_PORT
from backend.core.dependencies import get_app_settings
from backend.core.settings import get_settings


def test_config_constants():
    assert API_VERSION == "v1"
    assert API_V1_STR == "/api/v1"
    assert DEFAULT_APP_NAME == "Cypher-AI"
    assert DEFAULT_PORT == 8000


def test_get_app_settings_returns_cached_settings():
    result = get_app_settings()
    assert result is get_settings()
