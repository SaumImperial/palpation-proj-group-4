import json

import pytest
from fastapi.testclient import TestClient

from api import auth
from api.index import BASE_URL, app


@pytest.fixture
def users(tmp_path, monkeypatch):
    monkeypatch.setenv("PALPATION_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FAKE_DATA", "1")
    monkeypatch.delenv("PALPATION_AUTH", raising=False)
    salt, digest = auth.hash_password("correct horse")
    (tmp_path / "users.json").write_text(json.dumps({"carla": {"salt": salt, "hash": digest}}))
    return tmp_path


def test_open_when_no_users_file(tmp_path, monkeypatch):
    monkeypatch.setenv("PALPATION_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FAKE_DATA", "1")
    monkeypatch.delenv("PALPATION_AUTH", raising=False)
    c = TestClient(app, base_url=BASE_URL)
    assert c.get("/health").json()["auth_required"] is False
    assert c.get("/sessions").status_code == 200
    assert c.get("/auth/me").json() == {"username": "anonymous", "auth_required": False}


def test_login_required_and_flow(users):
    c = TestClient(app, base_url=BASE_URL)
    assert c.get("/health").json()["auth_required"] is True
    assert c.get("/sessions").status_code == 401
    assert c.get("/auth/me").status_code == 401
    assert c.post("/auth/login", json={"username": "carla", "password": "wrong"}).status_code == 401
    assert c.post("/auth/login", json={"username": "nobody", "password": "correct horse"}).status_code == 401
    r = c.post("/auth/login", json={"username": "carla", "password": "correct horse"})
    assert r.status_code == 200 and r.json()["username"] == "carla"
    assert auth.COOKIE in c.cookies
    assert c.get("/sessions").status_code == 200
    assert c.get("/auth/me").json()["username"] == "carla"
    assert c.post("/auth/logout").status_code == 204
    assert c.get("/sessions").status_code == 401


def test_tokens_expire_and_reject_tampering(users):
    tok = auth.issue_token("carla", now=1_000_000)
    assert auth.read_token(tok, now=1_000_000 + 10) == "carla"
    assert auth.read_token(tok, now=1_000_000 + auth.SESSION_SECONDS + 1) is None
    assert auth.read_token(tok[:-4] + "AAAA") is None
    assert auth.read_token("garbage") is None
    assert auth.read_token(auth.issue_token("ghost")) is None  # unknown user


def test_auth_env_overrides(users, monkeypatch):
    monkeypatch.setenv("PALPATION_AUTH", "0")
    assert TestClient(app, base_url=BASE_URL).get("/sessions").status_code == 200
