"""Base Pydantic models and request validation helper for Cypher-AI."""
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict

ModelT = TypeVar("ModelT", bound=BaseModel)


class BaseSchema(BaseModel):
    """Base model for all request and response schemas.

    Rules shared by every schema:

    - Unknown fields are rejected. This catches typos in requests and
      unexpected keys in responses.
    - Text values lose spaces at the start and end.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class BaseRequest(BaseSchema):
    """Base class for all request bodies.

    Subclasses add fields and Pydantic rules. They inherit the settings
    from ``BaseSchema``.
    """


def validate_request(model: type[ModelT], data: Any) -> ModelT:
    """Validate data with a request model and return the model instance.

    If validation fails, Pydantic raises ``ValidationError``. The registered
    ``pydantic_validation_error_handler`` changes it to HTTP 422 with the
    standard error envelope.
    """
    return model.model_validate(data)
