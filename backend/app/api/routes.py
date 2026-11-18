"""HTTP routes. In fake mode every route answers from ``fake.py``; otherwise
they return 501 until modules A, B and C are wired in."""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from .. import config
from . import fake, schemas

router = APIRouter()

_NOT_WIRED = "Real data pipeline not wired yet; run the backend with FAKE_DATA=1"


def _fake_or_501() -> None:
    if not config.fake_mode_enabled():
        raise HTTPException(status_code=501, detail=_NOT_WIRED)


def _check_fake_id(session_id: str) -> None:
    if session_id not in fake.fake_ids():
        raise HTTPException(status_code=404, detail=f"unknown session {session_id!r}")


@router.get("/health", response_model=schemas.HealthResponse)
def health() -> schemas.HealthResponse:
    return schemas.HealthResponse(status="ok", fake_data=config.fake_mode_enabled())


@router.get("/sessions", response_model=schemas.SessionList)
def list_sessions() -> schemas.SessionList:
    _fake_or_501()
    return fake.session_list()


@router.get("/sessions/{session_id}", response_model=schemas.SessionDetail)
def get_session(session_id: str) -> schemas.SessionDetail:
    _fake_or_501()
    _check_fake_id(session_id)
    return fake.detail(session_id)


@router.post("/sessions", response_model=schemas.SessionCreateResponse, status_code=201)
async def create_session(
    file: UploadFile = File(..., description="raw recording (CSV)"),
    participant_id: str = Form(...),
    role: str = Form(...),
    experience_level: str = Form(...),
    date: date = Form(...),
    notes: str | None = Form(None),
) -> schemas.SessionCreateResponse:
    _fake_or_501()
    n_bytes = 0
    while chunk := await file.read(1 << 20):
        n_bytes += len(chunk)
    return fake.create(file.filename or "upload.csv", n_bytes, participant_id)


@router.get("/sessions/{session_id}/heatmap", response_model=schemas.HeatmapResponse)
def get_heatmap(
    session_id: str,
    kind: Literal["coverage", "mean_pressure", "peak_pressure"] = "coverage",
) -> schemas.HeatmapResponse:
    _fake_or_501()
    _check_fake_id(session_id)
    return fake.heatmap(session_id, kind)


@router.get("/sessions/{session_id}/pressure", response_model=schemas.PressureSeriesResponse)
def get_pressure_series(
    session_id: str,
    source: Literal["pad_total", "finger_force_left", "finger_force_right"] = "pad_total",
) -> schemas.PressureSeriesResponse:
    _fake_or_501()
    _check_fake_id(session_id)
    return fake.pressure_series(session_id, source)


@router.get("/sessions/{session_id}/report", response_model=schemas.SummaryReport)
def get_report(session_id: str) -> schemas.SummaryReport:
    _fake_or_501()
    _check_fake_id(session_id)
    return fake.report(session_id)
