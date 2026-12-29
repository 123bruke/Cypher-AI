"""Shared asynchronous HTTP helpers for external biological providers.

All provider modules use the shared ``httpx.AsyncClient`` owned by the
application lifespan. This module adds:
- a global concurrency semaphore and per-provider rate limits;
- retries with exponential backoff and Retry-After support;
- a per-provider circuit breaker with recovery;
- in-flight request de-duplication;
- safe cancellation and in-process metrics.
"""
import asyncio
import logging
import time
from typing import Any, Awaitable
from urllib.parse import quote

import httpx

from backend.core import http_client as http_client_module
from backend.core.reliability import get_breaker, get_metrics
from backend.core.request_context import get_request_id
from backend.core.settings import CypherAISettings, get_settings

logger = logging.getLogger("backend")


class ProviderError(Exception):
    """Base error for a failed external provider request."""

    status = "error"
    safe_message = "Provider request failed"
    retryable = False
    counts_as_failure = False
    retry_after: float | None = None


class ProviderTimeout(ProviderError):
    """The provider did not answer before the timeout."""

    status = "timeout"
    safe_message = "Provider timed out"
    retryable = True
    counts_as_failure = True


class ProviderUnavailable(ProviderError):
    """The provider could not be reached or returned a server error."""

    status = "unavailable"
    safe_message = "Provider unavailable"
    retryable = True
    counts_as_failure = True


class ProviderRateLimited(ProviderUnavailable):
    """The provider returned HTTP 429."""

    safe_message = "Provider rate limit reached"
    retryable = True
    counts_as_failure = False


class ProviderNotFound(ProviderError):
    """The provider has no record for the requested identifier."""

    status = "not_found"
    safe_message = "Not found"


class ProviderClientError(ProviderError):
    """The provider rejected the request as a client error."""

    safe_message = "Provider rejected the request"


class ProviderCircuitOpen(ProviderUnavailable):
    """The provider circuit is open after repeated failures."""

    safe_message = "Provider temporarily disabled"
    retryable = False
    counts_as_failure = False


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

# Global concurrency semaphore, rebuilt when the loop or limit changes.
_semaphore_loop: asyncio.AbstractEventLoop | None = None
_semaphore_limit: int | None = None
_semaphore: asyncio.Semaphore | None = None

# In-flight requests for de-duplication: key -> (task, waiter count).
_inflight: dict[tuple, tuple[asyncio.Task, list[int]]] = {}


def get_rate_limiter(provider: str, min_interval: float) -> RateLimiter:
    """Return the limiter for a provider, updating its interval."""
    limiter = _rate_limiters.get(provider)
    if limiter is None:
        limiter = RateLimiter(min_interval)
        _rate_limiters[provider] = limiter
    else:
        limiter.min_interval = max(0.0, float(min_interval))
    return limiter


def _get_semaphore(limit: int) -> asyncio.Semaphore:
    global _semaphore_loop, _semaphore_limit, _semaphore
    loop = asyncio.get_running_loop()
    resolved_limit = max(1, int(limit))
    if (
        _semaphore is None
        or _semaphore_loop is not loop
        or _semaphore_limit != resolved_limit
    ):
        _semaphore = asyncio.Semaphore(resolved_limit)
        _semaphore_loop = loop
        _semaphore_limit = resolved_limit
    return _semaphore


def _get_shared_client() -> httpx.AsyncClient:
    """Return the shared client from the Task 7 lifecycle module."""
    return http_client_module.get_http_client()


def reset_transport_state() -> None:
    """Clear rate limits, semaphores, and in-flight entries. Used by tests."""
    _rate_limiters.clear()
    _inflight.clear()
    global _semaphore, _semaphore_loop, _semaphore_limit
    _semaphore = None
    _semaphore_loop = None
    _semaphore_limit = None


def _retry_after_seconds(value: str | None) -> float | None:
    """Parse an HTTP Retry-After header value in seconds."""
    if not value:
        return None
    try:
        parsed = float(value.strip())
    except ValueError:
        return None
    return max(0.0, parsed)


def _backoff_delay(attempt: int, settings: CypherAISettings) -> float:
    base = max(0.0, settings.external_retry_base_delay)
    maximum = max(0.0, settings.external_retry_max_delay)
    delay = base * (2 ** max(0, attempt - 1))
    return min(delay, maximum)


def _inflight_key(
    provider: str,
    method: str,
    url: str,
    params: dict[str, Any] | None,
    json_body: Any,
) -> tuple:
    return (
        id(asyncio.get_running_loop()),
        provider,
        method,
        url,
        repr(sorted(params.items())) if params else "",
        repr(json_body),
    )


async def _perform_request(
    provider: str,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None,
    json_body: Any,
    client: httpx.AsyncClient | None,
    settings: CypherAISettings,
) -> Any:
    active_client = client or _get_shared_client()
    try:
        response = await active_client.request(
            method,
            url,
            params=params,
            json=json_body,
            timeout=settings.external_request_timeout,
        )
    except httpx.TimeoutException as exc:
        raise ProviderTimeout("provider timeout") from exc
    except httpx.RequestError as exc:
        raise ProviderUnavailable("provider connection failed") from exc

    status_code = response.status_code
    if status_code == 404:
        raise ProviderNotFound("provider record not found")
    if status_code == 429:
        exc = ProviderRateLimited("provider rate limit reached")
        exc.retry_after = _retry_after_seconds(response.headers.get("Retry-After"))
        raise exc
    if status_code >= 500:
        raise ProviderUnavailable("provider temporarily unavailable")
    if status_code >= 400:
        raise ProviderClientError("provider rejected the request")
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderError("provider returned invalid data") from exc


async def _execute_with_reliability(
    provider: str,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None,
    json_body: Any,
    client: httpx.AsyncClient | None,
    settings: CypherAISettings,
    min_interval: float,
    max_retries: int | None,
) -> Any:
    limiter = get_rate_limiter(provider, min_interval)
    metrics = get_metrics(provider)
    breaker = get_breaker(
        provider,
        failure_threshold=settings.circuit_breaker_failure_threshold,
        recovery_timeout=settings.circuit_breaker_recovery_timeout,
    )
    retries_allowed = (
        settings.external_max_retries if max_retries is None else max_retries
    )
    max_attempts = max(1, int(retries_allowed) + 1)
    request_id = get_request_id()

    try:
        for attempt in range(1, max_attempts + 1):
            state = breaker.before_request()
            if state == "open":
                metrics.last_error = "circuit_open"
                logger.warning(
                    "Provider %s circuit open; failing fast request_id=%s",
                    provider,
                    request_id,
                )
                raise ProviderCircuitOpen("provider circuit open")

            semaphore = _get_semaphore(settings.external_max_concurrency)
            started = time.perf_counter()
            try:
                async with semaphore:
                    await limiter.acquire()
                    result = await _perform_request(
                        provider,
                        method,
                        url,
                        params=params,
                        json_body=json_body,
                        client=client,
                        settings=settings,
                    )
            except ProviderError as exc:
                duration_ms = (time.perf_counter() - started) * 1000.0
                metrics.requests += 1
                metrics.failures += 1
                metrics.last_error = type(exc).__name__
                metrics.last_duration_ms = duration_ms
                metrics.total_duration_ms += duration_ms
                if isinstance(exc, ProviderTimeout):
                    metrics.timeouts += 1
                    logger.warning(
                        "Provider %s timeout after %.1f ms request_id=%s",
                        provider,
                        duration_ms,
                        request_id,
                    )
                else:
                    logger.warning(
                        "Provider %s request failed: %s after %.1f ms request_id=%s",
                        provider,
                        type(exc).__name__,
                        duration_ms,
                        request_id,
                    )
                if exc.counts_as_failure:
                    breaker.record_failure()
                if exc.retryable and attempt < max_attempts:
                    if exc.retry_after is not None:
                        delay = min(
                            exc.retry_after,
                            settings.external_retry_max_delay,
                        )
                    else:
                        delay = _backoff_delay(attempt, settings)
                    metrics.retries += 1
                    logger.info(
                        "Retrying provider %s in %.2fs (attempt %s/%s) request_id=%s",
                        provider,
                        delay,
                        attempt + 1,
                        max_attempts,
                        request_id,
                    )
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                raise

            duration_ms = (time.perf_counter() - started) * 1000.0
            metrics.requests += 1
            metrics.successes += 1
            metrics.last_duration_ms = duration_ms
            metrics.total_duration_ms += duration_ms
            breaker.record_success()
            logger.info(
                "Provider %s %s succeeded in %.1f ms request_id=%s",
                provider,
                method,
                duration_ms,
                request_id,
            )
            return result
    except asyncio.CancelledError:
        metrics.cancellations += 1
        logger.info(
            "Provider %s request cancelled request_id=%s", provider, request_id
        )
        raise

    # Defensive fallback; the loop always returns or raises.
    raise ProviderUnavailable("provider request failed")


async def request_json(
    provider: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: Any = None,
    method: str = "GET",
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
    min_interval: float = 0.0,
    max_retries: int | None = None,
) -> Any:
    """Send an asynchronous GET or POST request and return decoded JSON.

    Identical in-flight requests share one task. Errors become provider
    exceptions with safe messages. Technical details go to the server log.
    """
    resolved = settings or get_settings()
    verb = method.upper()
    key = _inflight_key(provider, verb, url, params, json_body)
    existing = _inflight.get(key)
    if existing is not None:
        task, waiters = existing
        waiters[0] += 1
        logger.debug(
            "Reusing in-flight provider request provider=%s request_id=%s",
            provider,
            get_request_id(),
        )
    else:
        task = asyncio.create_task(
            _execute_with_reliability(
                provider,
                verb,
                url,
                params=params,
                json_body=json_body,
                client=client,
                settings=resolved,
                min_interval=min_interval,
                max_retries=max_retries,
            )
        )
        waiters = [1]
        _inflight[key] = (task, waiters)

        def _done(finished: asyncio.Task) -> None:
            _inflight.pop(key, None)
            if not finished.cancelled():
                # Mark any exception as retrieved so no warning is logged.
                finished.exception()

        task.add_done_callback(_done)

    try:
        return await asyncio.shield(task)
    finally:
        waiters[0] -= 1
        if waiters[0] <= 0:
            # Remove the entry before cancelling so a new request does not
            # reuse a task that is being cancelled.
            if _inflight.get(key) == (task, waiters):
                _inflight.pop(key, None)
            if not task.done():
                task.cancel()


async def post_json(
    provider: str,
    url: str,
    *,
    json_body: Any = None,
    params: dict[str, Any] | None = None,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
    min_interval: float = 0.0,
    max_retries: int | None = None,
) -> Any:
    """Send an asynchronous POST request and return decoded JSON."""
    return await request_json(
        provider,
        url,
        params=params,
        json_body=json_body,
        method="POST",
        client=client,
        settings=settings,
        min_interval=min_interval,
        max_retries=max_retries,
    )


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
