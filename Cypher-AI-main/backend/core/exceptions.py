"""Standardized exceptions and global error handlers for Cypher-AI backend.

Every error response from the API uses one envelope:

    {"error": {"code": "...", "message": "...", "status": 400}}

Validation errors add an "errors" list. Error messages never include
credentials, SQL text, or internal exception details.
"""
import logging
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("backend")

# Default error code for each HTTP status code.
STATUS_ERROR_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "VALIDATION_ERROR",
    429: "TOO_MANY_REQUESTS",
    500: "INTERNAL_ERROR",
    502: "BAD_GATEWAY",
    503: "SERVICE_UNAVAILABLE",
    504: "GATEWAY_TIMEOUT",
}


class ApiException(Exception):
    """Base exception for API errors with a consistent error code."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        error_code: str = "INTERNAL_ERROR",
        headers: dict[str, Any] | None = None,
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.status_code = status_code
        self.detail = detail
        self.error_code = error_code
        self.headers = headers or {}
        self.errors = errors
        super().__init__(detail)


class BadRequestException(ApiException):
    """Client error (400)."""

    def __init__(self, detail: str = "Bad request") -> None:
        super().__init__(status_code=400, detail=detail, error_code="BAD_REQUEST")


class UnauthorizedException(ApiException):
    """Unauthorized (401)."""

    def __init__(
        self,
        detail: str = "Unauthorized",
        headers: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            status_code=401,
            detail=detail,
            error_code="UNAUTHORIZED",
            headers=headers,
        )


class ForbiddenException(ApiException):
    """Forbidden (403)."""

    def __init__(self, detail: str = "Forbidden") -> None:
        super().__init__(status_code=403, detail=detail, error_code="FORBIDDEN")


class NotFoundException(ApiException):
    """Resource not found (404)."""

    def __init__(self, detail: str = "Resource not found") -> None:
        super().__init__(status_code=404, detail=detail, error_code="NOT_FOUND")


class ConflictException(ApiException):
    """Request conflicts with current data (409)."""

    def __init__(self, detail: str = "Resource conflict") -> None:
        super().__init__(status_code=409, detail=detail, error_code="CONFLICT")


class TooManyRequestsException(ApiException):
    """Rate limit reached (429)."""

    def __init__(self, detail: str = "Too many requests") -> None:
        super().__init__(
            status_code=429, detail=detail, error_code="TOO_MANY_REQUESTS"
        )


class ServiceUnavailableException(ApiException):
    """Dependency or service is unavailable (503)."""

    def __init__(self, detail: str = "Service unavailable") -> None:
        super().__init__(
            status_code=503, detail=detail, error_code="SERVICE_UNAVAILABLE"
        )


class ExternalServiceException(ApiException):
    """An external data provider failed or is unavailable (502)."""

    def __init__(self, detail: str = "External service unavailable") -> None:
        super().__init__(
            status_code=502, detail=detail, error_code="EXTERNAL_SERVICE_ERROR"
        )


class ExternalTimeoutException(ApiException):
    """An external data provider did not answer in time (504)."""

    def __init__(self, detail: str = "External service timed out") -> None:
        super().__init__(
            status_code=504, detail=detail, error_code="EXTERNAL_TIMEOUT"
        )


def _error_response(
    status_code: int,
    code: str,
    message: str,
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build an error response with the standard envelope."""
    payload: dict[str, Any] = {
        "code": code,
        "message": message,
        "status": status_code,
    }
    if errors:
        payload["errors"] = errors
    return JSONResponse(
        status_code=status_code,
        content={"error": payload},
        headers=headers or None,
    )


def _safe_validation_errors(
    exc: RequestValidationError | ResponseValidationError | ValidationError,
) -> list[dict[str, Any]]:
    """Return validation errors without request input or raw exception objects.

    Pydantic includes the rejected input and error context by default. These
    values can hold request bodies (for example passwords) and objects that
    cannot be serialized to JSON, so keep only location, message, and type.
    """
    safe: list[dict[str, Any]] = []
    for error in exc.errors():
        safe.append(
            {
                "loc": [str(part) for part in error.get("loc", ())],
                "msg": str(error.get("msg", "")),
                "type": str(error.get("type", "")),
            }
        )
    return safe


def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Handle FastAPI and Starlette HTTPException with the standard envelope."""
    code = STATUS_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return _error_response(
        exc.status_code, code, message, headers=getattr(exc, "headers", None)
    )


def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle request validation errors with safe details."""
    return _error_response(
        422,
        "VALIDATION_ERROR",
        "Validation failed",
        errors=_safe_validation_errors(exc),
    )


def pydantic_validation_error_handler(
    request: Request, exc: ValidationError
) -> JSONResponse:
    """Handle a Pydantic ValidationError raised in application code.

    FastAPI changes body validation errors to RequestValidationError before
    the route runs. A ValidationError can still come from validate_request,
    a dependency, or a service function. It returns the same 422 envelope as
    a body validation error.
    """
    return _error_response(
        422,
        "VALIDATION_ERROR",
        "Validation failed",
        errors=_safe_validation_errors(exc),
    )


def response_validation_exception_handler(
    request: Request, exc: ResponseValidationError
) -> JSONResponse:
    """Handle a response that does not match its declared schema."""
    logger.error(
        "Response validation failed on %s %s: %s",
        request.method,
        request.url.path,
        _safe_validation_errors(exc),
    )
    return _error_response(500, "INTERNAL_ERROR", "Internal server error")


def api_exception_handler(request: Request, exc: ApiException) -> JSONResponse:
    """Handle ApiException with the standard envelope."""
    if exc.status_code >= 500:
        logger.error(
            "API error %s on %s %s: %s",
            exc.status_code,
            request.method,
            request.url.path,
            type(exc).__name__,
        )
    return _error_response(
        exc.status_code,
        exc.error_code,
        exc.detail,
        errors=exc.errors,
        headers=exc.headers,
    )


def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    """Handle database constraint violations without exposing SQL details."""
    logger.warning(
        "Database constraint violation on %s %s", request.method, request.url.path
    )
    return _error_response(
        409, "CONFLICT", "The request conflicts with existing data"
    )


def database_exception_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Handle other database errors without exposing SQL or connection details."""
    logger.error(
        "Database error on %s %s: %s",
        request.method,
        request.url.path,
        type(exc).__name__,
    )
    return _error_response(503, "DATABASE_ERROR", "Database operation failed")


def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler for unhandled exceptions.

    Returns 500 with a generic message so internal details are not leaked.
    The full traceback goes to the server log only.
    """
    logger.exception(
        "Unhandled exception on %s %s", request.method, request.url.path
    )
    return _error_response(500, "INTERNAL_ERROR", "Internal server error")
