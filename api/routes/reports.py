"""PDF reports: one examination, or every examination as a zip."""

from __future__ import annotations

import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from .. import report_pdf
from ..analysis import metrics
from ..store import Store
from .common import store_of

router = APIRouter()


def write_one(store: Store, exam_id: str, trim: bool, folder: Path) -> Path:
    d = store.data(exam_id, trim)
    geometry = store.dataset.geometry
    return report_pdf.write_report(folder / f"{exam_id}_report.pdf", d.exam, d.proc, d.metrics, geometry, store.grid,
                                   d.dwell, metrics.feedback(d.metrics, geometry),
                                   reference=store.senior_average(trim), notes=store.notes.get(exam_id, ""),
                                   cohort=store.table(trim), events=store.transcript(exam_id, trim))


@router.get("/exams/{exam_id}/report.pdf")
def get_report(request: Request, exam_id: str, trim: bool = False):
    out = write_one(store_of(request), exam_id, trim, Path(tempfile.mkdtemp(prefix="palpation_report_")))
    return FileResponse(out, media_type="application/pdf", filename=out.name)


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
