import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def fake_client(monkeypatch) -> TestClient:
    """Client against the app with FAKE_DATA=1."""
    monkeypatch.setenv("FAKE_DATA", "1")
    return TestClient(app)


@pytest.fixture
def real_client(monkeypatch) -> TestClient:
    """Client against the app with fake mode off (real pipeline not wired yet)."""
    monkeypatch.delenv("FAKE_DATA", raising=False)
    return TestClient(app)
