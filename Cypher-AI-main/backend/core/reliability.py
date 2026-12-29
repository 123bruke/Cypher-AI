"""Lightweight reliability state for external data providers.

Tracks per-provider metrics and circuit-breaker state in process memory.
This module is intentionally small: it prepares the API for observability
without adding a metrics server or external dependency.
"""
import time
from dataclasses import dataclass

CLOSED = "closed"
OPEN = "open"
HALF_OPEN = "half_open"


@dataclass
class ProviderMetrics:
    """In-process counters and timings for one provider."""

    requests: int = 0
    successes: int = 0
    failures: int = 0
    timeouts: int = 0
    retries: int = 0
    cancellations: int = 0
    last_error: str | None = None
    last_duration_ms: float | None = None
    total_duration_ms: float = 0.0

    def snapshot(self) -> dict:
        average = (
            round(self.total_duration_ms / self.requests, 2)
            if self.requests
            else None
        )
        return {
            "requests": self.requests,
            "successes": self.successes,
            "failures": self.failures,
            "timeouts": self.timeouts,
            "retries": self.retries,
            "cancellations": self.cancellations,
            "last_error": self.last_error,
            "last_duration_ms": round(self.last_duration_ms, 2)
            if self.last_duration_ms is not None
            else None,
            "average_duration_ms": average,
        }


class CircuitBreaker:
    """Stop calls to a failing provider and allow slow recovery."""

    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 30.0):
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_timeout = max(0.0, float(recovery_timeout))
        self._failures = 0
        self._state = CLOSED
        self._opened_at = 0.0

    @property
    def state(self) -> str:
        return self._state

    def configure(self, failure_threshold: int, recovery_timeout: float) -> None:
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_timeout = max(0.0, float(recovery_timeout))

    def before_request(self) -> str:
        """Return the current state, moving OPEN to HALF_OPEN when due."""
        if self._state == OPEN:
            if time.monotonic() - self._opened_at >= self.recovery_timeout:
                self._state = HALF_OPEN
        return self._state

    def record_success(self) -> None:
        self._failures = 0
        self._state = CLOSED

    def record_failure(self) -> None:
        self._failures += 1
        if self._state == HALF_OPEN or self._failures >= self.failure_threshold:
            self._state = OPEN
            self._opened_at = time.monotonic()

    def reset(self) -> None:
        self._failures = 0
        self._state = CLOSED
        self._opened_at = 0.0

    def snapshot(self) -> dict:
        return {
            "state": self._state,
            "failures": self._failures,
            "failure_threshold": self.failure_threshold,
            "recovery_timeout_seconds": self.recovery_timeout,
        }


_metrics: dict[str, ProviderMetrics] = {}
_breakers: dict[str, CircuitBreaker] = {}


def get_metrics(provider: str) -> ProviderMetrics:
    """Return metrics for one provider, creating them on first use."""
    return _metrics.setdefault(provider, ProviderMetrics())


def get_breaker(
    provider: str,
    *,
    failure_threshold: int | None = None,
    recovery_timeout: float | None = None,
) -> CircuitBreaker:
    """Return the circuit breaker for one provider."""
    breaker = _breakers.get(provider)
    if breaker is None:
        breaker = CircuitBreaker(
            failure_threshold or 5,
            recovery_timeout if recovery_timeout is not None else 30.0,
        )
        _breakers[provider] = breaker
    elif failure_threshold is not None or recovery_timeout is not None:
        breaker.configure(
            failure_threshold if failure_threshold is not None else breaker.failure_threshold,
            recovery_timeout if recovery_timeout is not None else breaker.recovery_timeout,
        )
    return breaker


def provider_snapshot(provider: str) -> dict:
    """Return metrics and circuit state for one provider."""
    metrics = _metrics.get(provider, ProviderMetrics()).snapshot()
    breaker = _breakers.get(provider, CircuitBreaker()).snapshot()
    return {"provider": provider, **metrics, "circuit": breaker}


def reset_reliability_state() -> None:
    """Clear all metrics and circuit state. Used by tests and restarts."""
    _metrics.clear()
    _breakers.clear()
