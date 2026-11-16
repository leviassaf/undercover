from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def test_db(tmp_path, monkeypatch) -> None:
    """Point the backend at an empty database file of its own."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "test.db"))


@pytest.fixture
def client(test_db) -> Iterator[TestClient]:
    """A client for a backend with a freshly seeded database."""
    with TestClient(app) as test_client:
        yield test_client
