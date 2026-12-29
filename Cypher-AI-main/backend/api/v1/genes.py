"""API router for the genes domain.

This module is a placeholder for gene endpoints. It exists so the v1 API
can register a domain router with a stable prefix and tag. Endpoint
implementations are added in later tasks.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/genes", tags=["genes"])
