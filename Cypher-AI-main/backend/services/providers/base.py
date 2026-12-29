"""Shared asynchronous HTTP helpers for external biological providers.

All provider modules use the shared ``httpx.AsyncClient`` owned by the
application lifespan. A small rate limiter keeps requests below each
provider's documented limit, and callers can bound concurrent provider
requests with ``gather_with_concurrency``.
"""
import asyncio
import logging
from typing import Any, Awaitable
from urllib.parse import quote

import httpx

from backend.core import http_client as http_client_module
from backend.core.settings import CypherAISettings, get_settings

logger = logging.getLogger("backend")


class ProviderError(Exception):
    """Base error for a failed external provider request."""

    status = "error"
    safe_message = "Provider request failed"


class ProviderTimeout(ProviderError):
    """The provider did not answer before the timeout."""

    status = "timeout"
    safe_message = "Provider timed out"


class ProviderUnavailable(ProviderError):
    """The provider could not be reached or returned a server error."""

    status = "unavailable"
    safe_message = "Provider unavailable"


class ProviderNotFound(ProviderError):
    """The provider has no record for the requested identifier."""

    status = "not_found"
    safe_message = "Not found"


class RateLimiter:
    """Keep a minimum interval between requests to one provider."""

    def __init__(self, min_interval: float) -> None:
        self.min_interval = max(0.0, float(min_interval))
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock: asyncio.Lock | None = None
        self._last_request: float = 0.0

    def _ensure_loop_state(self, loop: asyncio.AbstractEventLoop) -> asyncio.Lock:
        if self._loop is not loop or self._lock is None:
            self._loop = loop
            self._lock = asyncio.Lock()
            self._last_request = 0.0
        return self._lock

    async def acquire(self) -> None:
        """Wait until the next request is allowed."""
        if self.min_interval <= 0:
            return
        loop = asyncio.get_running_loop()
        lock = self._ensure_loop_state(loop)
        async with lock:
            now = loop.time()
            wait = self._last_request + self.min_interval - now
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = loop.time()


# One limiter per provider, keyed by provider name.
_rate_limiters: dict[str, RateLimiter] = {}


def get_rate_limiter(provider: str, min_interval: float) -> RateLimiter:
    """Return the limiter for a provider, updating its interval."""
    limiter = _rate_limiters.get(provider)
    if limiter is None:
        limiter = RateLimiter(min_interval)
        _rate_limiters[provider] = limiter
    else:
        limiter.min_interval = max(0.0, float(min_interval))
    return limiter


def _get_shared_client() -> httpx.AsyncClient:
    """Return the shared client from the Task 7 lifecycle module."""
    return http_client_module.get_http_client()


async def request_json(
    provider: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
    min_interval: float = 0.0,
) -> Any:
    """Send an asynchronous GET request and return decoded JSON.

    Errors become provider exceptions with a safe message. Technical details
    (provider name, status code, exception type) go to the server log only.
    """
    resolved = settings or get_settings()
    limiter = get_rate_limiter(provider, min_interval)
    await limiter.acquire()
    active_client = client or _get_shared_client()
    timeout = resolved.external_request_timeout
    try:
        response = await active_client.get(url, params=params, timeout=timeout)
    except httpx.TimeoutException as exc:
        logger.warning("Provider %s request timed out (%s)", provider, type(exc).__name__)
        raise ProviderTimeout("provider timeout") from exc
    except httpx.RequestError as exc:
        logger.warning(
            "Provider %s connection failed: %s", provider, type(exc).__name__
        )
        raise ProviderUnavailable("provider connection failed") from exc

    status_code = response.status_code
    if status_code == 404:
        logger.info("Provider %s returned 404", provider)
        raise ProviderNotFound("provider record not found")
    if status_code == 429 or status_code >= 500:
        logger.warning("Provider %s returned HTTP %s", provider, status_code)
        raise ProviderUnavailable("provider temporarily unavailable")
    if status_code >= 400:
        logger.warning("Provider %s returned HTTP %s", provider, status_code)
        raise ProviderError("provider rejected the request")

    try:
        return response.json()
    except ValueError as exc:
        logger.warning("Provider %s returned invalid JSON", provider)
        raise ProviderError("provider returned invalid data") from exc


def quote_identifier(value: str) -> str:
    """Quote an identifier for safe use in a URL path."""
    return quote(value, safe="")


async def gather_with_concurrency(
    tasks: dict[str, Awaitable[Any]], limit: int
) -> dict[str, Any]:
    """Run provider tasks concurrently and keep individual results.

    Each value is either the task result or the exception raised by that
    task. Concurrency is bounded by a semaphore, so no more than ``limit``
    provider requests run at the same time.
    """
    semaphore = asyncio.Semaphore(max(1, int(limit)))

    async def run(name: str, awaitable: Awaitable[Any]) -> tuple[str, Any]:
        async with semaphore:
            try:
                return name, await awaitable
            except Exception as exc:  # keep partial results from other providers
                return name, exc

    results = await asyncio.gather(
        *(run(name, awaitable) for name, awaitable in tasks.items())
    )
    return dict(results)
