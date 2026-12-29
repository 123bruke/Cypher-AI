"""Asynchronous NCBI E-utilities client."""
from typing import Any

import httpx

from backend.core.settings import CypherAISettings, get_settings
from backend.services.providers.base import (
    ProviderError,
    ProviderNotFound,
    request_json,
)


def _is_numeric(value: str) -> bool:
    return value.isdigit()


async def fetch_gene(
    identifier: str,
    *,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> dict[str, Any]:
    """Fetch gene information from NCBI by numeric ID or human gene symbol."""
    resolved = settings or get_settings()
    base = resolved.ncbi_base_url.rstrip("/")
    request_kwargs = {
        "client": client,
        "settings": resolved,
        "min_interval": resolved.ncbi_min_interval,
    }

    gene_id = identifier if _is_numeric(identifier) else None
    if gene_id is None:
        search = await request_json(
            "ncbi",
            f"{base}/esearch.fcgi",
            params={
                "db": "gene",
                "term": f"{identifier}[sym] AND human[orgn]",
                "retmode": "json",
            },
            **request_kwargs,
        )
        id_list = (
            search.get("esearchresult", {}).get("idlist", [])
            if isinstance(search, dict)
            else []
        )
        if not id_list:
            raise ProviderNotFound("gene not found at NCBI")
        gene_id = str(id_list[0])

    summary = await request_json(
        "ncbi",
        f"{base}/esummary.fcgi",
        params={"db": "gene", "id": gene_id, "retmode": "json"},
        **request_kwargs,
    )
    record = (
        summary.get("result", {}).get(gene_id)
        if isinstance(summary, dict)
        else None
    )
    if not isinstance(record, dict) or record.get("error"):
        raise ProviderNotFound("gene not found at NCBI")
    if not record.get("name") and not record.get("description"):
        raise ProviderError("unexpected NCBI response")
    return {
        "gene_id": str(record.get("uid") or gene_id),
        "symbol": record.get("name"),
        "name": record.get("description"),
        "organism": record.get("organism", {}).get("scientificname")
        if isinstance(record.get("organism"), dict)
        else record.get("organism"),
        "chromosome": record.get("chromosome"),
        "map_location": record.get("maplocation"),
    }


async def check_availability(
    *,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> bool:
    """Check that NCBI E-utilities answers a lightweight request."""
    resolved = settings or get_settings()
    base = resolved.ncbi_base_url.rstrip("/")
    await request_json(
        "ncbi",
        f"{base}/einfo.fcgi",
        params={"db": "gene", "retmode": "json"},
        client=client,
        settings=resolved,
        min_interval=resolved.ncbi_min_interval,
        max_retries=0,
    )
    return True
