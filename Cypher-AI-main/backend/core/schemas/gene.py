"""Gene, protein, and lookup history schemas."""
from datetime import datetime
from typing import Any, Literal

from backend.core.schemas.base import BaseSchema

ProviderStatus = Literal[
    "ok", "not_found", "timeout", "unavailable", "error", "skipped"
]


class ProviderResult(BaseSchema):
    """Outcome of one external provider request."""

    provider: str
    status: ProviderStatus
    data: dict[str, Any] | None = None
    message: str | None = None


class GeneOverviewData(BaseSchema):
    """Combined provider results for one gene."""

    gene_id: str
    ensembl: ProviderResult
    ncbi: ProviderResult
    uniprot: ProviderResult
    partial: bool = False


class GeneOverviewResponse(BaseSchema):
    """Response for the gene overview endpoint."""

    success: bool = True
    data: GeneOverviewData


class ProteinData(BaseSchema):
    """Normalized protein record from UniProt."""

    accession: str
    entry_id: str | None = None
    protein_name: str | None = None
    genes: list[str] = []
    organism: str | None = None
    length: int | None = None


class ProteinResponse(BaseSchema):
    """Response for the protein endpoint."""

    success: bool = True
    data: ProteinData


class GeneLookupRecord(BaseSchema):
    """Stored record of one gene lookup request."""

    gene_id: str
    status_summary: str
    created_at: datetime


class GeneLookupHistoryData(BaseSchema):
    """List of stored gene lookup records."""

    gene_id: str
    items: list[GeneLookupRecord]


class GeneLookupHistoryResponse(BaseSchema):
    """Response for the gene lookup history endpoint."""

    success: bool = True
    data: GeneLookupHistoryData
