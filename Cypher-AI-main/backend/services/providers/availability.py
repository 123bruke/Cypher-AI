"""Provider availability checks and health snapshot assembly."""
import logging
from typing import Any

import httpx

from backend.core.reliability import provider_snapshot
from backend.core.schemas.health import ProviderHealth, ProvidersHealthData, ProvidersHealthResponse
from backend.core.settings import CypherAISettings, get_settings
from backend.services.providers import ensembl, ncbi, uniprot
from backend.services.providers.base import gather_with_concurrency

logger = logging.getLogger("backend")

PROVIDERS = ("ensembl", "ncbi", "uniprot")


async def check_providers_health(
    *,
    check_live: bool = False,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> ProvidersHealthResponse:
    """Return provider metrics, circuit state, and optional live checks."""
    resolved = settings or get_settings()
    live_results: dict[str, Any] = {}
    if check_live:
        checks: dict[str, Any] = {
            "ensembl": ensembl.check_availability(client=client, settings=resolved),
            "ncbi": ncbi.check_availability(client=client, settings=resolved),
            "uniprot": uniprot.check_availability(client=client, settings=resolved),
        }
        live_results = await gather_with_concurrency(
            checks, limit=resolved.external_max_concurrency
        )

    items: list[ProviderHealth] = []
    for provider in PROVIDERS:
        snapshot = provider_snapshot(provider)
        available: bool | None = None
        if check_live:
            outcome = live_results.get(provider)
            if isinstance(outcome, Exception):
                logger.warning(
                    "Provider %s availability check failed: %s",
                    provider,
                    type(outcome).__name__,
                )
                available = False
            else:
                available = bool(outcome)
        circuit = snapshot.pop("circuit")
        items.append(
            ProviderHealth(
                provider=provider,
                available=available,
                circuit=circuit["state"],
                requests=snapshot["requests"],
                successes=snapshot["successes"],
                failures=snapshot["failures"],
                timeouts=snapshot["timeouts"],
                retries=snapshot["retries"],
                cancellations=snapshot["cancellations"],
                last_error=snapshot["last_error"],
                last_duration_ms=snapshot["last_duration_ms"],
                average_duration_ms=snapshot["average_duration_ms"],
            )
        )
    return ProvidersHealthResponse(data=ProvidersHealthData(providers=items))
