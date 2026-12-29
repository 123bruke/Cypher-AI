"""Pydantic request models and helpers for Cypher-AI backend.

All JSON request bodies inherit from ``BaseRequest``. It gives clear and
consistent rules for every request:

- Unknown fields are rejected with HTTP 422.
- Text values lose spaces at the start and end.
- Field rules come from Pydantic types and ``Field`` limits.
- A body that fails validation returns the standard error envelope with an
  ``errors`` list. The rejected input is not echoed back.

Use ``validate_request`` to check data that did not come from FastAPI
validation, for example data from a worker or a service function.
"""
from typing import Annotated, Any, TypeVar

from pydantic import BaseModel, ConfigDict, Field

ModelT = TypeVar("ModelT", bound=BaseModel)

# A short text value that cannot be empty after whitespace is removed.
ShortText = Annotated[str, Field(min_length=1, max_length=255)]


class BaseRequest(BaseModel):
    """Base class for all request bodies.

    Subclasses add fields and Pydantic rules. They do not need to repeat
    these settings.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class PaginationRequest(BaseRequest):
    """Common query and body fields for paginated requests."""

    limit: int = Field(default=20, ge=1, le=100, description="Number of items")
    offset: int = Field(default=0, ge=0, description="Number of items to skip")


def validate_request(model: type[ModelT], data: Any) -> ModelT:
    """Validate data with a request model and return the model instance.

    If validation fails, Pydantic raises ``ValidationError``. The registered
    ``pydantic_validation_error_handler`` changes it to HTTP 422 with the
    standard error envelope.
    """
    return model.model_validate(data)
