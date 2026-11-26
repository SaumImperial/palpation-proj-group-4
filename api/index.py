"""FastAPI application entry point.

Run from the repository root (``npm run dev`` does this together with the
Next.js dev server)::

    FAKE_DATA=1 uvicorn api.index:app --reload --port 8000

Every route lives under ``/api/py`` so the Next.js rewrite in
``next.config.js`` can proxy it same-origin. Interactive docs at
http://localhost:3000/docs (or http://localhost:8000/api/py/docs directly).
"""

from __future__ import annotations

import os
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .routes import public, router, warm_up

API_PREFIX = "/api/py"
BASE_URL = f"http://testserver{API_PREFIX}"  # for TestClient(app, base_url=...)

app = FastAPI(
    title="Palpation data tool",
    version="0.1.0",
    description="Loads, processes, analyses and serves palpation data from the SiMMS sensorised breast model.",
    docs_url=f"{API_PREFIX}/docs",
    openapi_url=f"{API_PREFIX}/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public, prefix=API_PREFIX)
app.include_router(router, prefix=API_PREFIX)


@app.on_event("startup")
def _warm_up() -> None:
    """Start the slow cross-session ML analysis in the background so the first
    visit to a Paths tab does not wait for it (skipped in tests and fake mode)."""
    if os.environ.get("PALPATION_WARM_UP", "1") == "1" and not config.fake_mode_enabled():
        threading.Thread(target=warm_up, name="similarity-warm-up", daemon=True).start()
