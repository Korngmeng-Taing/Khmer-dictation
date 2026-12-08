"""Pytest fixtures for backend tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.core.rate_limit import limiter
from app.main import create_app


@pytest.fixture(autouse=True)
def _rate_limiter_disabled() -> Generator[None, None, None]:
    """Keep the shared in-memory limiter out of unrelated tests.

    Only the dedicated rate-limit test re-enables it (and resets storage).
    """
    original = limiter.enabled
    limiter.enabled = False
    yield
    limiter.enabled = original
    limiter.reset()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient with dependency overrides cleared after each test."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
