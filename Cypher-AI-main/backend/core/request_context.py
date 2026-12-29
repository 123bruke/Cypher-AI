"""Request id storage for logs and correlation across async calls."""
import re
import uuid
from contextvars import ContextVar

_request_id: ContextVar[str] = ContextVar("request_id", default="-")

_SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def new_request_id() -> str:
    """Return a new random request id."""
    return uuid.uuid4().hex


def clean_request_id(value: str | None) -> str | None:
    """Return a valid incoming request id or None if it is unsafe."""
    if value and _SAFE_ID.fullmatch(value):
        return value
    return None


def get_request_id() -> str:
    """Return the current request id, or '-' outside a request."""
    return _request_id.get()


def set_request_id(value: str):
    """Set the request id for the current async context and return the token."""
    return _request_id.set(value)


def reset_request_id(token) -> None:
    """Restore the previous request id."""
    _request_id.reset(token)
