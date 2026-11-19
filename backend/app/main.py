"""FastAPI application entry point.

Run from ``backend/``::

    FAKE_DATA=1 uvicorn app.main:app --reload --port 8000

Interactive docs at http://localhost:8000/docs.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .api.routes import public, router

app = FastAPI(
    title="Palpation data tool",
    version="0.1.0",
    description="Loads, processes, analyses and serves palpation data from the SiMMS sensorised breast model.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public)
app.include_router(router)
