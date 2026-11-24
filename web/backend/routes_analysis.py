"""Group analysis: every examination's measures side by side, and technique styles."""

from __future__ import annotations

from fastapi import APIRouter, Request

from . import payloads
from .core import analysis

router = APIRouter(prefix="/api/analysis")


@router.get("/styles")
def get_styles(request: Request, trim: bool = False):
    """Technique styles found by clustering, and a 2D map of every examination."""
    return payloads.clean(analysis.styles(request.app.state.store.table(trim)))
