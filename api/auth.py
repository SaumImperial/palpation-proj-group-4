"""Login for the API: users in ``data/users.json``, a signed HttpOnly cookie.

Why this and not a framework: the tool runs on a lab machine or a laptop for
a handful of named people; it needs to keep participant data off anyone who
merely finds the port, not to federate identities. Passwords are stored as
salted PBKDF2-SHA256 hashes (``scripts/add_user.py``), sessions are an
HMAC-signed ``user|expiry`` token in a cookie. The signing key is
``PALPATION_SECRET`` when set; otherwise a random key generated once and kept
in the gitignored ``data/.session_secret`` so sessions survive the backend's
restarts (the dev server reloads on every code change). From Carla's fix of 26 Nov.

Auth is required when a users file exists (or ``PALPATION_AUTH=1``). A fresh
clone with no users file stays open, and ``/health`` says so.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from fastapi import Cookie, HTTPException, Response

from . import config

COOKIE = "palpation_session"
SESSION_SECONDS = 12 * 3600
PBKDF2_ITERATIONS = 200_000

_process_secret: bytes | None = None


def _secret() -> bytes:
    global _process_secret
    env = os.environ.get("PALPATION_SECRET")
    if env:
        return env.encode()
    if _process_secret is None:
        path = Path(config.DATA_DIR) / ".session_secret"
        try:
            if path.is_file():
                _process_secret = bytes.fromhex(path.read_text().strip())
            else:
                _process_secret = secrets.token_bytes(32)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(_process_secret.hex())
                path.chmod(0o600)
        except (OSError, ValueError):
            _process_secret = _process_secret or secrets.token_bytes(32)
    return _process_secret


def auth_required() -> bool:
    if os.environ.get("PALPATION_AUTH", "").strip().lower() in {"0", "false", "off"}:
        return False
    return config.users_json().is_file() or os.environ.get("PALPATION_AUTH", "").strip().lower() in {"1", "true", "on"}


# ---- users file ----
def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return base64.b64encode(salt).decode(), base64.b64encode(digest).decode()


def load_users(path: Path | None = None) -> dict[str, dict]:
    path = path or config.users_json()
    if not path.is_file():
        return {}
    return json.loads(path.read_text())


def verify_password(username: str, password: str) -> bool:
    user = load_users().get(username)
    if not user:
        hash_password(password)  # constant-ish time whether or not the user exists
        return False
    _, digest = hash_password(password, base64.b64decode(user["salt"]))
    return hmac.compare_digest(digest, user["hash"])


# ---- tokens ----
def issue_token(username: str, now: float | None = None) -> str:
    expiry = int((now or time.time()) + SESSION_SECONDS)
    payload = f"{username}|{expiry}".encode()
    sig = hmac.new(_secret(), payload, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(payload + b"." + sig).decode()


def read_token(token: str | None, now: float | None = None) -> str | None:
    """Username for a valid, unexpired token, else None."""
    if not token:
        return None
    try:
        raw = base64.urlsafe_b64decode(token.encode())
        # the signature is the last 32 bytes (it may itself contain a "."), after the "." separator
        if len(raw) < 34 or raw[-33:-32] != b".":
            return None
        payload, sig = raw[:-33], raw[-32:]
        if not hmac.compare_digest(hmac.new(_secret(), payload, hashlib.sha256).digest(), sig):
            return None
        username, expiry = payload.decode().split("|")
        if int(expiry) < (now or time.time()):
            return None
        return username if username in load_users() else None
    except (ValueError, TypeError):
        return None


def set_session_cookie(response: Response, username: str) -> None:
    response.set_cookie(COOKIE, issue_token(username), max_age=SESSION_SECONDS, httponly=True, samesite="lax", secure=False, path="/")


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


# ---- dependencies ----
def current_user(palpation_session: str | None = Cookie(default=None)) -> str | None:
    if not auth_required():
        return "anonymous"
    return read_token(palpation_session)


def require_user(palpation_session: str | None = Cookie(default=None)) -> str:
    user = current_user(palpation_session)
    if user is None:
        raise HTTPException(status_code=401, detail="login required")
    return user
