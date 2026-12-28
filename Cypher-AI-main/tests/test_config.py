"""Tests for Pydantic Settings configuration loading."""
from backend.core.settings import CypherAISettings, get_settings


def test_default_settings():
    settings = CypherAISettings(_env_file=None)
    assert settings.app_name == "Cypher-AI"
    assert settings.app_version == "1.0.0"
    assert settings.api_prefix == "/api/v1"
    assert settings.port == 8000
    assert settings.cors_origins == "*"


def test_env_override(monkeypatch):
    monkeypatch.setenv("APP_NAME", "TestApp")
    monkeypatch.setenv("PORT", "9001")
    monkeypatch.setenv("CORS_ORIGINS", "https://a.com,https://b.com")
    settings = CypherAISettings(_env_file=None)
    assert settings.app_name == "TestApp"
    assert settings.port == 9001
    assert settings.cors_origins == "https://a.com,https://b.com"


def test_get_settings_is_cached():
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second


def test_debug_default_false():
    settings = CypherAISettings(_env_file=None)
    assert settings.debug is False
