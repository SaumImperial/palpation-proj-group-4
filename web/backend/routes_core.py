"""Main routes: loading data, one examination, the surface, the PDF report."""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter, Request, UploadFile
from fastapi.responses import FileResponse, Response

from . import payloads
import numpy as np

from .core import STUDY_FOLDER, DataError, config, metrics, report

router = APIRouter(prefix="/api")
ALLOWED = {".csv", ".json", ".npz"}


def store_of(request: Request):
    return request.app.state.store


@router.get("/status")
def status(request: Request):
    store = store_of(request)
    return {"loaded": store.dataset is not None, "version": store.version}


@router.post("/study")
def open_study(request: Request, version: str = config.DEFAULT_VERSION):
    """Load the study data (data/real) in one of its three versions."""
    store_of(request).open(STUDY_FOLDER, version)
    return payloads.dataset(store_of(request))


@router.post("/version")
def change_version(request: Request, version: str):
    """Reload whatever folder is open, in another version."""
    store = store_of(request)
    store.open(store.path or STUDY_FOLDER, version)
    return payloads.dataset(store)


@router.post("/upload")
async def upload(request: Request, files: list[UploadFile], version: str = config.DEFAULT_VERSION):
    """Recordings chosen in the browser are copied to a temporary folder and loaded from there."""
    wanted = [f for f in files if Path(f.filename or "").suffix.lower() in ALLOWED]
    if not any(Path(f.filename).suffix.lower() == ".csv" for f in wanted):
        raise DataError("No CSV files were chosen.", "Choose the recording CSV files, or the folder that holds them.")
    folder = Path(tempfile.mkdtemp(prefix="palpation_"))
    for f in wanted:
        (folder / Path(f.filename).name).write_bytes(await f.read())      # name only: never trust paths
    store = store_of(request)
    old = getattr(request.app.state, "upload_folder", None)
    recordings = [p for p in folder.glob("*.csv") if p.name not in ("exams.csv", "participants.csv")]
    try:
        store.open(recordings[0] if len(recordings) == 1 else folder, version)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    if old:
        shutil.rmtree(old, ignore_errors=True)
    request.app.state.upload_folder = folder
    return payloads.dataset(store)


@router.get("/dataset")
def get_dataset(request: Request):
    return payloads.dataset(store_of(request))


@router.get("/surface")
def get_surface(request: Request):
    return payloads.surface(store_of(request))


@router.get("/exams/{exam_id}")
def get_exam(request: Request, exam_id: str, trim: bool = False):
    store = store_of(request)
    return payloads.exam(store, store.data(exam_id, trim), trim)


@router.get("/exams/{exam_id}/pad")
def get_pad(request: Request, exam_id: str, trim: bool = False):
    """Pad frames as bytes: one per sensor, one frame per sample, rows then columns.

    Each value is the rise above resting, scaled so 255 = PAD_DISPLAY_MAX. That keeps the
    download small (about 2 KB per frame) and is all the picture needs."""
    pad = store_of(request).pad(exam_id, trim)
    scaled = np.clip(pad.frames / config.PAD_DISPLAY_MAX * 255, 0, 255).astype(np.uint8)
    return Response(scaled.tobytes(), media_type="application/octet-stream")


@router.get("/exams/{exam_id}/report.pdf")
def get_report(request: Request, exam_id: str, trim: bool = False):
    store = store_of(request)
    d = store.data(exam_id, trim)
    geometry = store.dataset.geometry
    out = write_one(store, exam_id, trim, Path(tempfile.mkdtemp(prefix="palpation_report_")))
    return FileResponse(out, media_type="application/pdf", filename=out.name)


def write_one(store, exam_id: str, trim: bool, folder: Path) -> Path:
    d = store.data(exam_id, trim)
    geometry = store.dataset.geometry
    return report.write_report(folder / f"{exam_id}_report.pdf", d.exam, d.proc, d.metrics, geometry, store.grid,
                               d.dwell, metrics.feedback(d.metrics, geometry),
                               reference=store.senior_average(trim), notes=store.notes.get(exam_id, ""),
                               cohort=store.table(trim), events=store.transcript(exam_id, trim))


@router.get("/reports.zip")
def get_all_reports(request: Request, trim: bool = False):
    """Every examination's PDF report in one zip file."""
    store = store_of(request)
    folder = Path(tempfile.mkdtemp(prefix="palpation_reports_"))
    out = folder / "palpation_reports.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for e in store.require().exams:
            pdf = write_one(store, e.exam_id, trim, folder)
            z.write(pdf, pdf.name)
            pdf.unlink()
    return FileResponse(out, media_type="application/zip", filename=out.name)
