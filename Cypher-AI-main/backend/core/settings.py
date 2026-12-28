"""Pydantic Settings configuration for Cypher-AI backend."""
from functools import lru_cache
from typing import Optional

from pydantic import Fieldq
from pydantic_settings import BaseSettings, SettingsConfigDict


class CypherAISettings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="Cypher-AI", env="APP_NAME")
    app_version: str = Field(default="1.0.0", env="APP_VERSION")
    debug: bool = Field(default=False, env="DEBUG")

    # API , prefix setting of api 
    api_prefix: str = Field(default="/api/v1", env="API_PREFIX")
    host: str = Field(default="0.0.0.0", env="HOST")
    port: int = Field(default=8000, env="PORT")
    #

    # CORS
    cors_origins: str = Field(default="*", env="CORS_ORIGINS")

    # Database (optional, for future use)
    database_url: str = Field(default="", env="DATABASE_URL")

    # Logging
    log_level: str = Field(default="INFO", env="LOG_LEVEL")

    # Security
    secret_key: str = Field(default="", env="SECRET_KEY")
    access_token_expire_minutes: int = Field(
        default=30, env="ACCESS_TOKEN_EXPIRE_MINUTES"
    )


@lru_cache
def get_settings() -> CypherAISettings:
    """Cached settings instance."""
    return CypherAISettings()
