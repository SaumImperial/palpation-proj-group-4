"""Every examination together (the measures table, group averages, the senior reference, technique styles),
and the search pattern of one examination."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from .. import payloads
from ..analysis import metrics, patterns, styles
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


@router.get("/analysis/similarity")
def get_similarity(request: Request, trim: bool = False):
    """Motion motifs over every examination and four ways of saying how alike two examinations are (ml/similarity.py)."""
    return payloads.clean(store_of(request).similarity(trim))


@router.get("/exams/{exam_id}/patterns")
def get_patterns(request: Request, exam_id: str, trim: bool = False):
    """Search pattern: regions and their sequence, direction of travel, episodes and thirds (analysis/patterns.py)."""
    return payloads.clean(store_of(request).patterns(exam_id, trim))


@router.get("/exams/{exam_id}/path-images")
def get_path_images(request: Request, exam_id: str, trim: bool = False,
                    size: int = Query(patterns.IMAGE_SIZE, ge=16, le=256)):
    """The contact path drawn in three views at one fixed scale, as base64 PNGs (brightness = time spent)."""
    store = store_of(request)
    images, source = patterns.trajectory_images(store.data(exam_id, trim).proc, store.require().geometry, size)
    return {"source": source, "size": size, "views": {k: patterns.png_b64(v) for k, v in images.items()},
            "bounds": {k: [list(a) for a in v] for k, v in patterns.VIEW_BOUNDS.items()}}


@router.get("/analysis/ideal-path")
def get_ideal_path(request: Request):
    """The ideal vertical-strip route over both breasts."""
    return payloads.ideal(store_of(request))


@router.get("/analysis/learned-route")
def get_learned_route(request: Request, trim: bool = False):
    """Zone order learnt from the most efficient examiners, and who they were."""
    return payloads.learned(store_of(request), trim)


@router.get("/analysis/skill")
def get_skill(request: Request, trim: bool = False):
    """Expert vs novice classifier: results, or what it is waiting for."""
    return payloads.clean(store_of(request).skill_check(trim))


@router.get("/analysis/transcript-check")
def get_transcript_check(request: Request):
    """Do side switches and lump reports in the transcripts show up in the sensor data?"""
    return payloads.clean(store_of(request).transcript_check())
