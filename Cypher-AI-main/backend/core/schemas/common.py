"""Reusable common schemas for requests and responses."""
from typing import Annotated

from pydantic import Field

from backend.core.schemas.base import BaseRequest, BaseSchema

# A short text value that cannot be empty after whitespace is removed.
ShortText = Annotated[str, Field(min_length=1, max_length=255)]


class PaginationRequest(BaseRequest):
    """Common fields for paginated requests."""

    limit: int = Field(default=20, ge=1, le=100, description="Number of items")
    offset: int = Field(default=0, ge=0, description="Number of items to skip")


class PaginationMeta(BaseSchema):
    """Pagination details for paginated responses."""

    total: int = Field(ge=0, description="Total number of matching items")
    limit: int = Field(ge=1, le=100, description="Maximum items per page")
    offset: int = Field(ge=0, description="Number of items skipped")
