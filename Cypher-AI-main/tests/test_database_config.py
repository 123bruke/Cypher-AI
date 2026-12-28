"""Tests for PostgreSQL settings loading."""
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.core.settings import CypherAISettings, get_settings


def test_database_defaults_are_present() -> None:
    settings = CypherAISettings(_env_file=None)
    assert settings.db_host == "127.0.0.1"
    assert settings.db_port == 5432
    assert settings.db_user == "postgres"
    assert settings.db_name == "cypher_ai"
    assert settings.db_pool_size == 5
    assert settings.db_echo is False


def test_database_env_vars_are_loaded(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DB_HOST", "db.internal")
    monkeypatch.setenv("DB_PORT", "6543")
    monkeypatch.setenv("DB_USER", "cypher")
    monkeypatch.setenv("DB_PASSWORD", "p@ss word")
    monkeypatch.setenv("DB_NAME", "cypher_prod")
    monkeypatch.setenv("DB_POOL_SIZE", "12")

    settings = CypherAISettings(_env_file=None)

    assert settings.db_host == "db.internal"
    assert settings.db_port == 6543
    assert settings.db_user == "cypher"
    assert settings.db_password == "p@ss word"
    assert settings.db_name == "cypher_prod"
    assert settings.db_pool_size == 12


def test_async_url_is_built_from_parts(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DB_HOST", "127.0.0.1")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_USER", "cypher")
    monkeypatch.setenv("DB_PASSWORD", "s3cret")
    monkeypatch.setenv("DB_NAME", "cypher_test")

    settings = CypherAISettings(_env_file=None)
    url = settings.async_database_url

    assert url.startswith("postgresql+asyncpg://")
    assert "cypher" in url
    assert "cypher_test" in url
    assert "@127.0.0.1:5432/" in url


def test_async_url_encodes_special_password_characters(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DB_PASSWORD", "p@ss/word?x")

    url = CypherAISettings(_env_file=None).async_database_url

    assert "p%40ss%2Fword%3Fx" in url


def test_database_url_override_switches_to_asyncpg(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/mydb")
    assert CypherAISettings(_env_file=None).async_database_url == (
        "postgresql+asyncpg://u:p@localhost:5432/mydb"
    )


def test_postgres_scheme_override_switches_to_asyncpg(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@localhost:5432/mydb")
    assert CypherAISettings(_env_file=None).async_database_url == (
        "postgresql+asyncpg://u:p@localhost:5432/mydb"
    )


def test_asyncpg_url_is_kept_as_is(monkeypatch) -> None:
    original = "postgresql+asyncpg://u:p@localhost:5432/mydb"
    monkeypatch.setenv("DATABASE_URL", original)
    assert CypherAISettings(_env_file=None).async_database_url == original


def test_env_example_documents_database_settings() -> None:
    text = Path(__file__).resolve().parents[1].joinpath(".env.example").read_text(
        encoding="utf-8"
    )
    for key in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"):
        assert f"{key}=" in text


def test_source_has_no_hardcoded_database_password() -> None:
    settings_file = (
        Path(__file__).resolve().parents[1]
        / "backend"
        / "core"
        / "settings.py"
    ).read_text(encoding="utf-8")
    assert 'db_password: str = Field(default=""' in settings_file


def test_database_url_with_unknown_scheme_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "mysql://u:p@localhost:3306/mydb")
    with pytest.raises(ValidationError, match="DATABASE_URL must start with"):
        CypherAISettings(_env_file=None)


def test_blank_required_database_settings_are_rejected(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    for key in ("DB_HOST", "DB_USER", "DB_NAME"):
        monkeypatch.setenv("DB_PORT", "5432")
        monkeypatch.setenv(key, "   ")
        with pytest.raises(ValidationError, match=f"{key.lower()} must not be empty"):
            CypherAISettings(_env_file=None)
        monkeypatch.setenv(key, "ok")


def test_db_port_out_of_range_is_rejected(monkeypatch) -> None:
    for bad_port in ("0", "70000"):
        monkeypatch.setenv("DB_PORT", bad_port)
        with pytest.raises(ValidationError):
            CypherAISettings(_env_file=None)


def test_invalid_pool_settings_are_rejected(monkeypatch) -> None:
    cases = {
        "DB_POOL_SIZE": "0",
        "DB_MAX_OVERFLOW": "-1",
        "DB_POOL_TIMEOUT": "0",
        "DB_POOL_RECYCLE": "-2",
    }
    for key, bad_value in cases.items():
        monkeypatch.setenv(key, bad_value)
        with pytest.raises(ValidationError):
            CypherAISettings(_env_file=None)
        monkeypatch.delenv(key)


def test_whitespace_in_required_settings_is_stripped(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "  ")
    monkeypatch.setenv("DB_HOST", "  db.internal  ")
    monkeypatch.setenv("DB_USER", " cypher ")
    monkeypatch.setenv("DB_NAME", " cypher_db ")

    settings = CypherAISettings(_env_file=None)

    assert settings.database_url == ""
    assert settings.db_host == "db.internal"
    assert settings.db_user == "cypher"
    assert settings.db_name == "cypher_db"


def test_get_settings_returns_cached_instance(monkeypatch) -> None:
    get_settings.cache_clear()
    try:
        first = get_settings()
        second = get_settings()
        assert first is second
    finally:
        get_settings.cache_clear()
