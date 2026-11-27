"""Every examination together: the measures table, group averages, the senior reference and technique styles."""

from __future__ import annotations

from fastapi import APIRouter, Request

from .. import payloads
from ..analysis import metrics, styles
from .common import store_of

router = APIRouter()


def _group_rows(table, column: str, category: str) -> list[dict]:
    means = metrics.group_means(table, column)
    counts = table.groupby(column).size()
    return [{"category": category, "group": str(name), "count": int(counts[name]), **means.loc[name].to_dict()}
            for name in means.index]


@router.get("/table")
def get_table(request: Request, trim: bool = False):
    """Every examination's measures, plus averages: over everyone, and per experience level and mode
    (those two need participants.csv / exams.csv in the data folder; otherwise everyone is "unknown")."""
    table = store_of(request).table(trim)
    overall = {"category": "All", "group": "All examinations", "count": int(len(table)),
               **table.drop(columns=metrics.INFO_COLUMNS).mean(numeric_only=True).to_dict()}
    return payloads.clean({
        "rows": table.to_dict(orient="records"),
        "groups": [overall] + _group_rows(table, "level", "Experience") + _group_rows(table, "mode", "Mode"),
    })


@router.get("/reference")
def get_reference(request: Request, trim: bool = False):
    """Average of every measure over the senior clinicians (null if there are none)."""
    return payloads.clean(store_of(request).senior_average(trim))


@router.get("/analysis/styles")
def get_styles(request: Request, trim: bool = False):
    """Technique styles found by clustering, and a 2D map of every examination."""
    return payloads.clean(styles.styles(store_of(request).table(trim)))
