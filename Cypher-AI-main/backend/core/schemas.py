"""Shared Pydantic schemas for Cypher-AI backend."""
from typing import Any

from pydantic import BaseModel, Field


class BaseResponse(BaseModel):
    """Base response envelope for all API responses."""

    success: bool = True
    data: Any | None = None


class ErrorDetail(BaseModel):
    """Standard error payload returned under the "error" key."""

    code: str
    message: str
    status: int
    errors: list[dict[str, Any]] | None = None


class ErrorResponse(BaseModel):
    """Standard error response envelope for all API errors."""

    error: ErrorDetail


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = "ok"
    app: str = "Cypher-AI"
    version: str = "1.0.0"


class ReadinessResponse(BaseModel):
    """Database readiness response schema."""

    status: str = "ready"
    database: str = "connected"
