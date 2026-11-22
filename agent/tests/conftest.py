import pytest
from fastapi.testclient import TestClient

from agent import client
from backend.main import app


@pytest.fixture
def api(test_db, monkeypatch) -> TestClient:
    """Point the agent at a backend with a fresh database."""
    monkeypatch.setattr(client, "backend", lambda: TestClient(app))
    return TestClient(app)
