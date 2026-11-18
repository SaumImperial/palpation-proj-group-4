"""The web server. Start it with run_full.command / run_team.command, or:

    PALP_EDITION=full  .venv/bin/python -m uvicorn backend.app:app --port 8765
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import routes_core
from .core import PalpationError
from .store import Store

DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
log = logging.getLogger("palpation")


def create_app(edition: str | None = None) -> FastAPI:
    edition = (edition or os.environ.get("PALP_EDITION", "full")).lower()
    app = FastAPI(title="Palpation Review")
    app.state.store = Store(edition)
    app.include_router(routes_core.router)
    if edition == "full":
        from . import routes_teaching
        app.include_router(routes_teaching.router)

    # the browser always gets a plain message and a hint, never a stack trace
    @app.exception_handler(PalpationError)
    async def our_error(request: Request, err: PalpationError):
        return JSONResponse({"message": err.message, "hint": err.hint}, status_code=400)

    @app.exception_handler(RequestValidationError)
    async def bad_request(request: Request, err: RequestValidationError):
        return JSONResponse({"message": "The request was not understood.",
                             "hint": "Reload the page and try again."}, status_code=400)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, err: Exception):
        log.exception("Unexpected error")
        return JSONResponse({"message": "Something unexpected went wrong.",
                             "hint": "Your data has not been changed. The details are in the server window."},
                            status_code=500)

    page = "index.html" if edition == "full" else "team.html"
    if DIST.is_dir():
        @app.get("/")
        def home():
            # always check for a newer page, so a rebuilt front end shows up straight away
            return FileResponse(DIST / page, headers={"Cache-Control": "no-cache"})
        app.mount("/", StaticFiles(directory=DIST), name="site")
    return app


app = create_app()
