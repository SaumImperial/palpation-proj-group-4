import os

import pytest

os.environ.setdefault("PALPATION_WARM_UP", "0")  # no background ML thread in tests
from fastapi.testclient import TestClient

from api.index import BASE_URL, app


@pytest.fixture
def fake_client(monkeypatch) -> TestClient:
    """Client against the app with FAKE_DATA=1."""
    monkeypatch.setenv("FAKE_DATA", "1")
    monkeypatch.setenv("PALPATION_AUTH", "0")  # login is covered by test_auth.py
    return TestClient(app, base_url=BASE_URL)


@pytest.fixture
def real_client(monkeypatch) -> TestClient:
    """Client against the app with fake mode off (real pipeline not wired yet)."""
    monkeypatch.delenv("FAKE_DATA", raising=False)
    monkeypatch.setenv("PALPATION_AUTH", "0")
    return TestClient(app, base_url=BASE_URL)
