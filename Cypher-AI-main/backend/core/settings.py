"""Pydantic Settings configuration for Cypher-AI backend."""
from functools import lru_cache

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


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

    # Database (PostgreSQL)
    # Set DATABASE_URL to use a full connection string. Otherwise the
    # connection is built from the DB_* values below.
    database_url: str = Field(default="", env="DATABASE_URL")
    db_host: str = Field(default="127.0.0.1", env="DB_HOST")
    db_port: int = Field(default=5432, ge=1, le=65535, env="DB_PORT")
    db_user: str = Field(default="postgres", env="DB_USER")
    db_password: str = Field(default="", env="DB_PASSWORD")
    db_name: str = Field(default="cypher_ai", env="DB_NAME")
    db_pool_size: int = Field(default=5, ge=1, env="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=10, ge=0, env="DB_MAX_OVERFLOW")
    db_pool_timeout: int = Field(default=30, ge=1, env="DB_POOL_TIMEOUT")
    db_pool_recycle: int = Field(default=1800, ge=-1, env="DB_POOL_RECYCLE")
    db_pool_pre_ping: bool = Field(default=True, env="DB_POOL_PRE_PING")
    db_connect_timeout: int = Field(default=10, ge=1, env="DB_CONNECT_TIMEOUT")
    db_echo: bool = Field(default=False, env="DB_ECHO")

    # External HTTP clients
    http_timeout: float = Field(default=30.0, ge=0.1, env="HTTP_TIMEOUT")
    http_connect_timeout: float = Field(
        default=10.0, ge=0.1, env="HTTP_CONNECT_TIMEOUT"
    )
    http_max_connections: int = Field(
        default=20, ge=1, env="HTTP_MAX_CONNECTIONS"
    )
    http_max_keepalive_connections: int = Field(
        default=10, ge=0, env="HTTP_MAX_KEEPALIVE_CONNECTIONS"
    )

    # External biological data providers
    external_max_concurrency: int = Field(
        default=5, ge=1, le=50, env="EXTERNAL_MAX_CONCURRENCY"
    )
    external_request_timeout: float = Field(
        default=15.0, ge=0.1, env="EXTERNAL_REQUEST_TIMEOUT"
    )
    ensembl_base_url: str = Field(
        default="https://rest.ensembl.org", env="ENSEMBL_BASE_URL"
    )
    ncbi_base_url: str = Field(
        default="https://eutils.ncbi.nlm.nih.gov/entrez/eutils",
        env="NCBI_BASE_URL",
    )
    uniprot_base_url: str = Field(
        default="https://rest.uniprot.org", env="UNIPROT_BASE_URL"
    )
    ensembl_min_interval: float = Field(
        default=0.07, ge=0.0, env="ENSEMBL_MIN_INTERVAL"
    )
    ncbi_min_interval: float = Field(
        default=0.34, ge=0.0, env="NCBI_MIN_INTERVAL"
    )
    uniprot_min_interval: float = Field(
        default=0.1, ge=0.0, env="UNIPROT_MIN_INTERVAL"
    )

    # External provider reliability
    external_max_retries: int = Field(
        default=2, ge=0, le=10, env="EXTERNAL_MAX_RETRIES"
    )
    external_retry_base_delay: float = Field(
        default=0.2, ge=0.0, env="EXTERNAL_RETRY_BASE_DELAY"
    )
    external_retry_max_delay: float = Field(
        default=5.0, ge=0.0, env="EXTERNAL_RETRY_MAX_DELAY"
    )
    circuit_breaker_failure_threshold: int = Field(
        default=5, ge=1, env="CIRCUIT_BREAKER_FAILURE_THRESHOLD"
    )
    circuit_breaker_recovery_timeout: float = Field(
        default=30.0, ge=0.0, env="CIRCUIT_BREAKER_RECOVERY_TIMEOUT"
    )

    # Logging
    log_level: str = Field(default="INFO", env="LOG_LEVEL")

    # Security
    secret_key: str = Field(default="", env="SECRET_KEY")
    access_token_expire_minutes: int = Field(
        default=30, env="ACCESS_TOKEN_EXPIRE_MINUTES"
    )

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        """Reject full URLs that do not point to PostgreSQL."""
        value = value.strip()
        if value and not value.startswith(
            ("postgres://", "postgresql://", "postgresql+asyncpg://")
        ):
            raise ValueError(
                "DATABASE_URL must start with postgresql+asyncpg://, "
                "postgresql://, or postgres://"
            )
        return value

    @field_validator("db_host", "db_user", "db_name")
    @classmethod
    def _validate_required_text(cls, value: str, info: ValidationInfo) -> str:
        """Reject empty or blank required database settings."""
        value = value.strip()
        if not value:
            raise ValueError(f"{info.field_name} must not be empty")
        return value

    @property
    def async_database_url(self) -> str:
        """Return the PostgreSQL connection URL for the asyncpg driver."""
        if self.database_url:
            url = self.database_url
            if url.startswith("postgres://"):
                url = "postgresql+asyncpg://" + url[len("postgres://") :]
            elif url.startswith("postgresql://"):
                url = "postgresql+asyncpg://" + url[len("postgresql://") :]
            return url
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> CypherAISettings:
    """Cached settings instance."""
    return CypherAISettings()