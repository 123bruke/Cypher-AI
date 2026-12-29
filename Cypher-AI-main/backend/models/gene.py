"""Database model for gene lookup history."""
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class GeneLookup(Base):
    """One recorded gene lookup and its provider outcome summary."""

    __tablename__ = "gene_lookups"

    id: Mapped[int] = mapped_column(primary_key=True)
    gene_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    status_summary: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
