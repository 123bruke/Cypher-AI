"""Health check response schemas."""
from backend.core.schemas.base import BaseSchema


class HealthResponse(BaseSchema):
    """Health check response schema."""

    status: str = "ok"
    app: str = "Cypher-AI"
    version: str = "1.0.0"


class ReadinessResponse(BaseSchema):
    """Database readiness response schema."""

    status: str = "ready"
    database: str = "connected"
