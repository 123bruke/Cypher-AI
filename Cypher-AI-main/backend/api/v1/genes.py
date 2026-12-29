"""API router for asynchronous gene lookup endpoints."""
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database import get_db
from backend.core.schemas.gene import (
    GeneLookupHistoryResponse,
    GeneOverviewResponse,
)
from backend.services.genes import get_gene_lookup_history, get_gene_overview

router = APIRouter(prefix="/genes", tags=["genes"])

GeneId = Annotated[
    str,
    Path(
        min_length=1,
        max_length=100,
        pattern=r"^[A-Za-z0-9_.-]+$",
        description="Gene symbol, NCBI gene ID, or Ensembl gene ID",
    ),
]


@router.get(
    "/{gene_id}",
    response_model=GeneOverviewResponse,
    summary="Get gene overview from external providers",
    responses={
        404: {"description": "Gene not found"},
        502: {"description": "External provider failed"},
        504: {"description": "External provider timed out"},
    },
)
async def get_gene(
    gene_id: GeneId,
    db: AsyncSession = Depends(get_db),
) -> GeneOverviewResponse:
    """Fetch gene data from Ensembl, NCBI, and UniProt concurrently."""
    return await get_gene_overview(gene_id, db=db)


@router.get(
    "/{gene_id}/history",
    response_model=GeneLookupHistoryResponse,
    summary="Get stored lookup history for a gene",
)
async def gene_history(
    gene_id: GeneId,
    db: AsyncSession = Depends(get_db),
) -> GeneLookupHistoryResponse:
    """Read recent lookup records for a gene from PostgreSQL."""
    return await get_gene_lookup_history(db, gene_id)
