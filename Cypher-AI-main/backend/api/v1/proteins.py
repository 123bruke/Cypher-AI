"""API router for asynchronous protein endpoints."""
from typing import Annotated

from fastapi import APIRouter, Path

from backend.core.schemas.gene import ProteinResponse
from backend.services.genes import get_protein

router = APIRouter(prefix="/proteins", tags=["proteins"])

Accession = Annotated[
    str,
    Path(
        min_length=1,
        max_length=32,
        pattern=r"^[A-Za-z0-9_.-]+$",
        description="UniProt protein accession",
    ),
]


@router.get(
    "/{accession}",
    response_model=ProteinResponse,
    summary="Get protein information from UniProt",
    responses={
        404: {"description": "Protein not found"},
        502: {"description": "External provider failed"},
        504: {"description": "External provider timed out"},
    },
)
async def get_protein_by_accession(accession: Accession) -> ProteinResponse:
    """Fetch one protein record from UniProt asynchronously."""
    return await get_protein(accession)
