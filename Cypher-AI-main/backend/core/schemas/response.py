"""Response envelopes and shared response schemas."""
from typing import Any

from backend.core.schemas.base import BaseSchema


class BaseResponse(BaseSchema):
    """Base response envelope for all API responses."""

    success: bool = True
    data: Any | None = None


class ErrorDetail(BaseSchema):
    """Standard error payload returned under the "error" key."""

    code: str
    message: str
    status: int
    errors: list[dict[str, Any]] | None = None


class ErrorResponse(BaseSchema):
    """Standard error response envelope for all API errors."""

    error: ErrorDetail


class MessageData(BaseSchema):
    """Data payload with one message."""

    message: str


class APIRootResponse(BaseSchema):
    """Response for the API v1 root endpoint."""

    success: bool = True
    data: MessageData


class APIInfoData(BaseSchema):
    """Data payload for the API information endpoint."""

    version: str
    status: str


class APIInfoResponse(BaseSchema):
    """Response for the API information endpoint."""

    success: bool = True
    data: APIInfoData
