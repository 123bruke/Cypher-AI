"""PostgreSQL database infrastructure for Cypher-AI.

Public API:
    Base                -- shared SQLAlchemy declarative model base
    get_engine          -- process-wide asynchronous engine
    dispose_engine      -- dispose the engine on shutdown
    get_session_factory -- asynchronous session factory bound to the engine
    get_db              -- FastAPI dependency that yields a request session
"""
from backend.core.database.base import Base
from backend.core.database.engine import (
    create_engine_from_settings,
    dispose_engine,
    get_engine,
)
from backend.core.database.session import get_db, get_session_factory

__all__ = [
    "Base",
    "create_engine_from_settings",
    "dispose_engine",
    "get_db",
    "get_engine",
    "get_session_factory",
]
