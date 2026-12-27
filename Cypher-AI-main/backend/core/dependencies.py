"""Reusable dependency injection helpers for Cypher-AI backend."""
from typing import Annotated

from fastapi import Depends

from backend.core.settings import CypherAISettings, get_settings


def get_app_settings() -> Annotated[CypherAISettings, Depends(get_settings)]:
    """Dependency that returns the application settings singleton."""
    return get_settings()
