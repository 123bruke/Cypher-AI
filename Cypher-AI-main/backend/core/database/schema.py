"""Create database tables for registered ORM models."""
import logging

from backend.core.database.base import Base
from backend.core.database.engine import get_engine

logger = logging.getLogger("backend")


async def create_tables() -> None:
    """Create missing tables for all registered models.

    The app has no migration tool yet. Startup calls this best-effort: when
    PostgreSQL is unreachable, the app still starts and the readiness
    endpoint reports the outage.
    """
    # Importing the models package registers the models on Base.metadata.
    import backend.models  # noqa: F401

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
