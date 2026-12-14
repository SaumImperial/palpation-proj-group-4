"""FastAPI application entry point.

Run from the repository root (``npm run dev`` starts it together with the Next.js dev server)::

    python -m uvicorn api.index:app --reload --port 8000

Every route lives under ``/api/py`` so the Next.js rewrite in ``next.config.js`` can proxy it
same-origin. Interactive docs: http://localhost:3000/docs (or http://localhost:8000/api/py/docs).

Errors: the browser always gets JSON ``{"message", "hint"}`` (shown in the banner), and the
details are logged in this terminal.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import config
from .errors import PalpationError
from .routes import protected, public
from .store import Store

API_PREFIX = "/api/py"
log = logging.getLogger("palpation")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="Palpation data tool",
    version="0.2.0",
    description="Loads, processes, analyses and serves palpation data from the SiMMS sensorised breast model.",
    docs_url=f"{API_PREFIX}/docs",
    openapi_url=f"{API_PREFIX}/openapi.json",
)
app.state.store = Store()

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public, prefix=API_PREFIX)
app.include_router(protected, prefix=API_PREFIX)

# The desktop app serves the built front end from the same address, so it needs no proxy or CORS.
if config.WEB_DIR:
    app.mount("/", StaticFiles(directory=config.WEB_DIR, html=True), name="web")


@app.exception_handler(PalpationError)
async def our_error(request: Request, err: PalpationError):
    log.warning("%s %s -> %s", request.method, request.url.path, err)
    return JSONResponse({"message": err.message, "hint": err.hint}, status_code=400)


@app.exception_handler(HTTPException)
async def http_error(request: Request, err: HTTPException):
    log.warning("%s %s -> %s %s", request.method, request.url.path, err.status_code, err.detail)
    return JSONResponse({"message": str(err.detail), "hint": ""}, status_code=err.status_code)


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, err: RequestValidationError):
    log.warning("%s %s -> invalid request: %s", request.method, request.url.path, err.errors())
    return JSONResponse({"message": "The request was not understood.", "hint": "Reload the page and try again."},
                        status_code=400)


@app.exception_handler(Exception)
async def unexpected(request: Request, err: Exception):
    log.exception("Unexpected error on %s %s", request.method, request.url.path)
    return JSONResponse({"message": "Something unexpected went wrong.",
                         "hint": "Your data has not been changed. The details are in the backend terminal."},
                        status_code=500)
