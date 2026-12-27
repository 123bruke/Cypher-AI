"""Core configuration constants for Cypher-AI.

This module holds static configuration values separate from runtime settings.
Runtime settings come from Pydantic Settings (core/settings.py).
"""
from typing import Final

# API Versioning
API_VERSION: Final[str] = "v1"
API_V1_STR: Final[str] = "/api/v1"

# Default values (overridden by environment in settings.py)
DEFAULT_APP_NAME: Final[str] = "Cypher-AI"
DEFAULT_APP_VERSION: Final[str] = "1.0.0"
DEFAULT_PORT: Final[int] = 8000
DEFAULT_HOST: Final[str] = "0.0.0.0"
