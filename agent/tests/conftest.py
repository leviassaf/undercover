from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from agent import api, harness
from backend.main import app


@pytest.fixture
def backend(test_db, monkeypatch) -> Iterator[TestClient]:
    """Point the agent's API at a backend with a fresh database."""
    with TestClient(app) as test_client:
        monkeypatch.setattr(api, "http", lambda: test_client)
        yield test_client


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch) -> None:
    """Keep the model retry tests fast."""
    monkeypatch.setattr(harness, "RETRY_DELAY", 0)
