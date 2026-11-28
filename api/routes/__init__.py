"""HTTP routes, all mounted under /api/py by index.py.

`public` needs no login (health and sign-in); every route in `protected` needs the session cookie.
"""

from fastapi import APIRouter, Depends

from .. import auth
from . import analysis, data, exams, notes, planner, reports
from .auth_routes import router as public

protected = APIRouter(dependencies=[Depends(auth.require_user)])
for module in (data, exams, analysis, planner, reports, notes):
    protected.include_router(module.router)

__all__ = ["public", "protected"]
