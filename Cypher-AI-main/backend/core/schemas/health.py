"""Health check response schemas."""
from backend.core.schemas.base import BaseSchema


class HealthResponse(BaseSchema):
    """Health check response schema."""

    status: str = "ok"
    app: str = "Cypher-AI"
    version: str = "1.0.0"


class LivenessResponse(BaseSchema):
    """Liveness response schema (no database query)."""

    status: str = "alive"
    app: str = "Cypher-AI"
    version: str = "1.0.0"
    database_lifecycle: str = "new"


class ReadinessResponse(BaseSchema):
    """Database readiness response schema."""

    status: str = "ready"
    database: str = "connected"


class ProviderHealth(BaseSchema):
    """Health and reliability state for one external provider."""

    provider: str
    available: bool | None = None
    circuit: str
    requests: int = 0
    successes: int = 0
    failures: int = 0
    timeouts: int = 0
    retries: int = 0
    cancellations: int = 0
    last_error: str | None = None
    last_duration_ms: float | None = None
    average_duration_ms: float | None = None


class ProvidersHealthData(BaseSchema):
    """Provider status list payload."""

    providers: list[ProviderHealth]


class ProvidersHealthResponse(BaseSchema):
    """Response for the external provider health endpoint."""

    success: bool = True
    data: ProvidersHealthData
