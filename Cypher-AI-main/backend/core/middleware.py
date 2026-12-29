"""Request tracing middleware with request ids and duration logging."""
import asyncio
import logging
import time

from starlette.datastructures import MutableHeaders

from backend.core.request_context import (
    clean_request_id,
    new_request_id,
    reset_request_id,
    set_request_id,
)

logger = logging.getLogger("backend.access")

REQUEST_ID_HEADER = "X-Request-ID"


class RequestContextMiddleware:
    """Add a request id to logs and the response, and log request duration."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = None
        for raw_name, raw_value in scope.get("headers", ()):
            if raw_name.lower() == REQUEST_ID_HEADER.lower().encode():
                incoming = raw_value.decode("latin-1")
                break
        request_id = clean_request_id(incoming) or new_request_id()
        token = set_request_id(request_id)
        method = scope.get("method", "GET")
        path = scope.get("path", "")
        start = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except asyncio.CancelledError:
            logger.info(
                "Request cancelled method=%s path=%s request_id=%s",
                method,
                path,
                request_id,
            )
            raise
        finally:
            duration_ms = (time.perf_counter() - start) * 1000.0
            logger.info(
                "HTTP %s %s status=%s duration_ms=%.2f request_id=%s",
                method,
                path,
                status_code,
                duration_ms,
                request_id,
            )
            reset_request_id(token)
