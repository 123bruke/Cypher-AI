"""API router for the proteins domain.

This module is a placeholder for protein endpoints. It exists so the v1 API
can register a domain router with a stable prefix and tag. Endpoint
implementations are added in later tasks.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/proteins", tags=["proteins"])
