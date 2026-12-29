"""Asynchronous Ensembl REST API client."""
from typing import Any

import httpx

from backend.core.settings import CypherAISettings, get_settings
from backend.services.providers.base import (
    ProviderError,
    quote_identifier,
    request_json,
)


def is_ensembl_id(value: str) -> bool:
    """Return True if the value looks like an Ensembl gene identifier."""
    return value.strip().upper().startswith("ENSG")


async def fetch_gene(
    identifier: str,
    *,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> dict[str, Any]:
    """Fetch gene information from Ensembl by ID or human gene symbol."""
    resolved = settings or get_settings()
    base = resolved.ensembl_base_url.rstrip("/")
    if is_ensembl_id(identifier):
        url = f"{base}/lookup/id/{quote_identifier(identifier)}"
    else:
        url = f"{base}/lookup/symbol/homo_sapiens/{quote_identifier(identifier)}"
    payload = await request_json(
        "ensembl",
        url,
        params={"expand": 1},
        client=client,
        settings=resolved,
        min_interval=resolved.ensembl_min_interval,
    )
    if not isinstance(payload, dict) or not payload.get("id"):
        raise ProviderError("unexpected Ensembl response")
    return {
        "id": payload.get("id"),
        "symbol": payload.get("display_name"),
        "name": payload.get("description"),
        "biotype": payload.get("biotype"),
        "species": payload.get("species"),
        "chromosome": payload.get("seq_region_name"),
        "start": payload.get("start"),
        "end": payload.get("end"),
        "strand": payload.get("strand"),
    }


async def check_availability(
    *,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> bool:
    """Check that the Ensembl REST API answers a lightweight request."""
    resolved = settings or get_settings()
    base = resolved.ensembl_base_url.rstrip("/")
    await request_json(
        "ensembl",
        f"{base}/info/software",
        client=client,
        settings=resolved,
        min_interval=resolved.ensembl_min_interval,
        max_retries=0,
    )
    return True
