"""Health check and sign-in. These are the only routes that work without the session cookie."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from .. import auth

router = APIRouter()


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


@router.get("/health")
def health():
    return {"status": "ok", "auth_required": auth.auth_required()}


@router.post("/auth/login")
def login(body: LoginRequest, response: Response):
    if not auth.auth_required():
        return {"username": "anonymous", "auth_required": False}
    if not auth.verify_password(body.username, body.password):
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    auth.set_session_cookie(response, body.username)
    return {"username": body.username, "auth_required": True}


@router.post("/auth/logout", status_code=204)
def logout(response: Response) -> Response:
    auth.clear_session_cookie(response)
    response.status_code = 204
    return response


@router.get("/auth/me")
def me(user: str | None = Depends(auth.current_user)):
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in.")
    return {"username": user, "auth_required": auth.auth_required()}
