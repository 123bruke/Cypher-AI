"""Shared Pydantic schemas for Cypher-AI backend."""
from typing import Any

from pydantic import BaseModel, Field


class BaseResponse(BaseModel):
    """Base response envelope for all API responses."""

    success: bool = True
    data: Any | None = None


class ErrorDetail(BaseModel):
    """Single error detail in an error response."""

    loc: list[str] | None = None
    msg: str | None = None
    type: str | None = None


class ErrorResponse(BaseModel):
    """Standard error response envelope."""

    success: bool = False
    error: dict[str, Any] | None = None


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = "ok"
    app: str = "Cypher-AI"
    version: str = "1.0.0"


class ReadinessResponse(BaseModel):
    """Database readiness response schema."""

    status: str = "ready"
    database: str = "connected"
