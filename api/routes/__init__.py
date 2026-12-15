"""HTTP routes, all mounted under /api/py by index.py. The app runs on the user's own computer and
serves only 127.0.0.1, so there is no sign-in: access to the data is controlled by who receives it."""

from fastapi import APIRouter

from . import analysis, data, exams, health, notes, planner, reports

router = APIRouter()
for module in (health, data, exams, analysis, planner, reports, notes):
    router.include_router(module.router)

__all__ = ["router"]
