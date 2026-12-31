"""PostgreSQL database infrastructure for Cypher-AI.

Public API:
    Base                -- shared SQLAlchemy declarative model base
    get_engine          -- process-wide asynchronous engine
    dispose_engine      -- dispose the engine on shutdown
    get_session_factory -- asynchronous session factory bound to the engine
    create_session_factory -- build a factory bound to a given engine
    get_db              -- FastAPI dependency that yields a request session
    get_db_transaction  -- FastAPI dependency that commits on success
    transaction         -- async context manager for commit/rollback
    session_scope       -- async context manager for background sessions
    create_tables       -- create missing tables for registered models
    DatabaseLifecycle   -- database startup/shutdown lifecycle manager
"""
from backend.core.database.base import Base
from backend.core.database.engine import (
    create_engine_from_settings,
    dispose_engine,
    get_engine,
)
from backend.core.database.lifecycle import (
    DatabaseLifecycle,
    get_database_lifecycle,
    reset_database_lifecycle,
    shutdown_database,
    start_database,
)
from backend.core.database.schema import create_tables
from backend.core.database.session import (
    create_session_factory,
    get_db,
    get_db_transaction,
    get_session_factory,
    session_scope,
    transaction,
)

__all__ = [
    "Base",
    "DatabaseLifecycle",
    "create_engine_from_settings",
    "create_session_factory",
    "create_tables",
    "dispose_engine",
    "get_database_lifecycle",
    "get_db",
    "get_db_transaction",
    "get_engine",
    "get_session_factory",
    "reset_database_lifecycle",
    "session_scope",
    "shutdown_database",
    "start_database",
    "transaction",
]