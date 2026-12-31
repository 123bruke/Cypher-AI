"""Unit tests for request context middleware."""
import asyncio

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from backend.core.middleware import RequestContextMiddleware, REQUEST_ID_HEADER
from backend.core.request_context import get_request_id


def _endpoint(request):
    return PlainTextResponse("ok")


def _make_app():
    app = Starlette(routes=[Route("/path", _endpoint)])
    app.add_middleware(RequestContextMiddleware)
    return app


def test_middleware_adds_request_id_header():
    with TestClient(_make_app()) as client:
        response = client.get("/path")
    assert response.status_code == 200
    assert response.headers["x-request-id"]


def test_middleware_reuses_safe_incoming_id():
    with TestClient(_make_app()) as client:
        response = client.get("/path", headers={REQUEST_ID_HEADER: "safe-id_1"})
    assert response.headers["x-request-id"] == "safe-id_1"


def test_middleware_replaces_unsafe_incoming_id():
    with TestClient(_make_app()) as client:
        response = client.get("/path", headers={REQUEST_ID_HEADER: "bad id"})
    assert response.headers["x-request-id"] != "bad id"


def test_middleware_resets_context_after_request():
    with TestClient(_make_app()) as client:
        client.get("/path")
    assert get_request_id() == "-"


def test_middleware_logs_non_http_scope_directly():
    async def run():
        scope = {"type": "websocket", "path": "/ws"}
        received = []

        async def receive():
            return {"type": "websocket.connect"}

        async def send(message):
            received.append(message)

        async def inner(scope, receive, send):
            await send({"type": "websocket.accept"})

        middleware = RequestContextMiddleware(inner)
        await middleware(scope, receive, send)
        return received

    result = asyncio.run(run())
    assert result == [{"type": "websocket.accept"}]
