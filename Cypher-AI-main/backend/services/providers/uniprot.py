"""Asynchronous UniProt REST API client."""
from typing import Any

import httpx

from backend.core.settings import CypherAISettings, get_settings
from backend.services.providers.base import (
    ProviderError,
    ProviderNotFound,
    quote_identifier,
    request_json,
)


def _query_for(identifier: str) -> str:
    if identifier.strip().upper().startswith("ENSG"):
        return f"xref:ensembl-{identifier}"
    return f"gene_exact:{identifier} AND organism_id:9606"


async def fetch_gene(
    identifier: str,
    *,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> dict[str, Any]:
    """Fetch protein information linked to a gene from UniProt."""
    resolved = settings or get_settings()
    base = resolved.uniprot_base_url.rstrip("/")
    payload = await request_json(
        "uniprot",
        f"{base}/uniprotkb/search",
        params={
            "query": _query_for(identifier),
            "fields": "accession,id,protein_name,gene_names,organism_name,length",
            "format": "json",
            "size": 1,
        },
        client=client,
        settings=resolved,
        min_interval=resolved.uniprot_min_interval,
    )
    results = payload.get("results", []) if isinstance(payload, dict) else []
    if not results:
        raise ProviderNotFound("no protein found at UniProt")
    return _normalize_entry(results[0])


async def fetch_protein(
    accession: str,
    *,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> dict[str, Any]:
    """Fetch one protein record from UniProt by accession."""
    resolved = settings or get_settings()
    base = resolved.uniprot_base_url.rstrip("/")
    payload = await request_json(
        "uniprot",
        f"{base}/uniprotkb/{quote_identifier(accession)}.json",
        client=client,
        settings=resolved,
        min_interval=resolved.uniprot_min_interval,
    )
    if not isinstance(payload, dict) or not payload.get("primaryAccession"):
        raise ProviderError("unexpected UniProt response")
    return _normalize_entry(payload)


def _normalize_entry(entry: dict[str, Any]) -> dict[str, Any]:
    protein_name = None
    description = entry.get("proteinDescription")
    if isinstance(description, dict):
        recommended = description.get("recommendedName")
        if isinstance(recommended, dict):
            full_name = recommended.get("fullName")
            if isinstance(full_name, dict):
                protein_name = full_name.get("value")
    gene_names = entry.get("genes")
    genes: list[str] = []
    if isinstance(gene_names, list):
        for gene in gene_names:
            if not isinstance(gene, dict):
                continue
            primary = gene.get("geneName")
            if isinstance(primary, dict) and primary.get("value"):
                genes.append(str(primary["value"]))
    organism = entry.get("organism")
    organism_name = organism.get("scientificName") if isinstance(organism, dict) else None
    return {
        "accession": entry.get("primaryAccession"),
        "entry_id": entry.get("uniProtkbId"),
        "protein_name": protein_name,
        "genes": genes,
        "organism": organism_name,
        "length": entry.get("sequence", {}).get("length")
        if isinstance(entry.get("sequence"), dict)
        else None,
    }


async def check_availability(
    *,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> bool:
    """Check that the UniProt REST API answers a lightweight request."""
    resolved = settings or get_settings()
    base = resolved.uniprot_base_url.rstrip("/")
    await request_json(
        "uniprot",
        f"{base}/uniprotkb/search",
        params={"query": "reviewed:true", "size": 0, "format": "json"},
        client=client,
        settings=resolved,
        min_interval=resolved.uniprot_min_interval,
        max_retries=0,
    )
    return True
