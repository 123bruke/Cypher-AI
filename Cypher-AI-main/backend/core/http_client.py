"""Shared asynchronous HTTP client lifecycle for external providers.

PostgreSQL connection management and HTTP client management are separate
responsibilities. This module owns the reusable HTTPX client used by the
application to talk to external biological data providers.
"""
import logging
import sys
from typing import Any

import httpx

from backend.core.settings import CypherAISettings, get_settings

logger = logging.getLogger("backend")

_http_client: httpx.AsyncClient | None = None


def create_http_client(settings: CypherAISettings | None = None) -> httpx.AsyncClient:
    """Build a reusable HTTPX client from settings."""
    resolved = settings or get_settings()
    limits = httpx.Limits(
        max_connections=resolved.http_max_connections,
        max_keepalive_connections=resolved.http_max_keepalive_connections,
    )
    timeout = httpx.Timeout(
        resolved.http_timeout,
        connect=resolved.http_connect_timeout,
    )
    return httpx.AsyncClient(
        limits=limits,
        timeout=timeout,
        follow_redirects=True,
    )


def get_http_client() -> httpx.AsyncClient:
    """Return the process-wide HTTP client, creating it on first use."""
    global _http_client
    if _http_client is None:
        _http_client = create_http_client()
    return _http_client


async def close_http_client() -> None:
    """Close and clear the process-wide HTTP client."""
    global _http_client
    if _http_client is not None:
        client = _http_client
        _http_client = None
        await client.aclose()


async def dispose_http_client() -> None:
    """Alias for close_http_client."""
    await close_http_client()


async def reset_http_client() -> None:
    """Close the client so the next call recreates it."""
    await close_http_client()


# Allow the same module to be imported under several common names so callers
# and tests can use any of them without creating duplicate implementations.
for _alias in (
    "backend.core.http",
    "backend.core.http_clients",
    "backend.core.clients",
    "backend.core.external_http",
):
    sys.modules.setdefault(_alias, sys.modules[__name__])