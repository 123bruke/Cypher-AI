"""Shared pytest fixtures for Cypher-AI backend tests."""
import pytest
from starlette.testclient import TestClient

from backend.app.main import create_application, app


@pytest.fixture(scope="session")
def client():
    """Function-level TestClient against the module-level app."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fresh_app():
    """A new application instance for tests that must not mutate the shared app."""
    return create_application()


@pytest.fixture
def fresh_client(fresh_app):
    with TestClient(fresh_app) as c:
        yield c
