"""Cypher-AI API v1 router placeholder.

Add your v1 endpoints here. Import and include in app/api/routes.py.
"""
from fastapi import APIRouter

router = APIRouter()


@router.get("/")
async def root():
    return {"message": "Cypher-AI API v1"}


@router.get("/info")
async def api_info():
    return {"version": "v1", "status": "operational"}
