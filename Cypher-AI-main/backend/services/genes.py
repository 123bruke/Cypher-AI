"""Gene and protein services with concurrent external provider requests.

The service layer owns provider selection, concurrent calls, error mapping,
and best-effort async database logging of gene lookups.
"""
import logging
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database import transaction
from backend.core.exceptions import (
    ExternalServiceException,
    ExternalTimeoutException,
    NotFoundException,
)
from backend.core.schemas.gene import (
    GeneLookupHistoryData,
    GeneLookupHistoryResponse,
    GeneLookupRecord,
    GeneOverviewData,
    GeneOverviewResponse,
    ProteinData,
    ProteinResponse,
    ProviderResult,
)
from backend.core.settings import CypherAISettings, get_settings
from backend.models import GeneLookup
from backend.services.providers import ensembl, ncbi, uniprot
from backend.services.providers.base import (
    ProviderError,
    ProviderNotFound,
    ProviderTimeout,
    ProviderUnavailable,
    gather_with_concurrency,
)

logger = logging.getLogger("backend")

_PROVIDERS = ("ensembl", "ncbi", "uniprot")


def _is_numeric(value: str) -> bool:
    return value.isdigit()


def _selected_providers(identifier: str) -> tuple[str, ...]:
    """Pick providers that can resolve this identifier type."""
    if _is_numeric(identifier):
        return ("ncbi",)
    if ensembl.is_ensembl_id(identifier):
        return ("ensembl", "uniprot")
    return ("ensembl", "ncbi", "uniprot")


def _result(provider: str, status: str, data: dict | None = None, message: str | None = None) -> ProviderResult:
    return ProviderResult(
        provider=provider,
        status=status,
        data=data,
        message=message,
    )


def _error_result(provider: str, exc: Exception) -> ProviderResult:
    if isinstance(exc, ProviderTimeout):
        return _result(provider, "timeout", message=exc.safe_message)
    if isinstance(exc, ProviderNotFound):
        return _result(provider, "not_found", message=exc.safe_message)
    if isinstance(exc, ProviderUnavailable):
        return _result(provider, "unavailable", message=exc.safe_message)
    if isinstance(exc, ProviderError):
        return _result(provider, "error", message=exc.safe_message)
    logger.warning(
        "Provider %s raised unexpected error: %s", provider, type(exc).__name__
    )
    return _result(provider, "error", message="Provider request failed")


async def get_gene_overview(
    gene_id: str,
    *,
    db: AsyncSession | None = None,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> GeneOverviewResponse:
    """Fetch gene data from the selected providers concurrently.

    Successful provider results are kept when another provider fails.
    If every required provider fails, an API exception gives a consistent
    error response.
    """
    resolved = settings or get_settings()
    selected = _selected_providers(gene_id)

    calls: dict[str, Any] = {}
    if "ensembl" in selected:
        calls["ensembl"] = ensembl.fetch_gene(
            gene_id, client=client, settings=resolved
        )
    if "ncbi" in selected:
        calls["ncbi"] = ncbi.fetch_gene(gene_id, client=client, settings=resolved)
    if "uniprot" in selected:
        calls["uniprot"] = uniprot.fetch_gene(
            gene_id, client=client, settings=resolved
        )

    outcomes = await gather_with_concurrency(
        calls, limit=resolved.external_max_concurrency
    )

    results: dict[str, ProviderResult] = {}
    for provider in _PROVIDERS:
        if provider not in selected:
            results[provider] = _result(
                provider,
                "skipped",
                message="Provider does not accept this identifier type",
            )
            continue
        outcome = outcomes.get(provider)
        if isinstance(outcome, Exception):
            results[provider] = _error_result(provider, outcome)
        elif isinstance(outcome, dict):
            results[provider] = _result(provider, "ok", data=outcome)
        else:
            logger.warning("Provider %s returned an invalid result", provider)
            results[provider] = _result(
                provider, "error", message="Provider request failed"
            )

    queried = [results[provider] for provider in selected]
    successes = [item for item in queried if item.status == "ok"]
    failures = [
        item for item in queried if item.status in ("timeout", "unavailable", "error")
    ]
    not_found = [item for item in queried if item.status == "not_found"]

    if not successes:
        if failures:
            if all(item.status == "timeout" for item in failures):
                raise ExternalTimeoutException("External providers timed out")
            raise ExternalServiceException("External providers are unavailable")
        if not_found and len(not_found) == len(queried):
            raise NotFoundException("Gene not found")
        raise ExternalServiceException("External providers are unavailable")

    partial = bool(failures or not_found)
    response = GeneOverviewResponse(
        data=GeneOverviewData(
            gene_id=gene_id,
            ensembl=results["ensembl"],
            ncbi=results["ncbi"],
            uniprot=results["uniprot"],
            partial=partial,
        )
    )
    if db is not None:
        await record_gene_lookup(db, gene_id, results)
    return response


async def record_gene_lookup(
    db: AsyncSession,
    gene_id: str,
    results: dict[str, ProviderResult],
) -> None:
    """Store a compact lookup summary using the async session (best effort).

    A database problem must not fail a successful provider lookup, so errors
    are logged and the transaction is rolled back.
    """
    summary = ",".join(
        f"{provider}:{results[provider].status}" for provider in _PROVIDERS
    )[:100]
    try:
        async with transaction(db):
            db.add(GeneLookup(gene_id=gene_id, status_summary=summary))
    except Exception as exc:
        logger.warning("Gene lookup record failed: %s", type(exc).__name__)


async def get_gene_lookup_history(
    db: AsyncSession, gene_id: str, limit: int = 20
) -> GeneLookupHistoryResponse:
    """Read stored lookup records for a gene using the async session."""
    result = await db.execute(
        select(GeneLookup)
        .where(GeneLookup.gene_id == gene_id)
        .order_by(GeneLookup.created_at.desc(), GeneLookup.id.desc())
        .limit(limit)
    )
    records = result.scalars().all()
    items = [
        GeneLookupRecord(
            gene_id=record.gene_id,
            status_summary=record.status_summary,
            created_at=record.created_at,
        )
        for record in records
    ]
    return GeneLookupHistoryResponse(
        data=GeneLookupHistoryData(gene_id=gene_id, items=items)
    )


async def get_protein(
    accession: str,
    *,
    client: httpx.AsyncClient | None = None,
    settings: CypherAISettings | None = None,
) -> ProteinResponse:
    """Fetch one protein record from UniProt and map provider errors."""
    resolved = settings or get_settings()
    try:
        data = await uniprot.fetch_protein(
            accession, client=client, settings=resolved
        )
    except ProviderNotFound as exc:
        raise NotFoundException("Protein not found") from exc
    except ProviderTimeout as exc:
        raise ExternalTimeoutException("External provider timed out") from exc
    except ProviderUnavailable as exc:
        raise ExternalServiceException("External provider unavailable") from exc
    except ProviderError as exc:
        raise ExternalServiceException("External provider request failed") from exc
    except Exception as exc:
        logger.warning("UniProt protein request failed: %s", type(exc).__name__)
        raise ExternalServiceException("External provider request failed") from exc
    return ProteinResponse(data=ProteinData.model_validate(data))
