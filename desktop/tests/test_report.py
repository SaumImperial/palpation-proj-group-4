import pytest

from palpation import metrics, processing, report
from palpation.errors import ReportError
from tests.helpers import GEOMETRY, make_exam, make_samples, raster


def _parts():
    exam = make_exam(make_samples(raster(-60, -8, 40, 160)))
    proc = processing.process(exam, GEOMETRY)
    grid = metrics.CoverageGrid(GEOMETRY)
    m = metrics.compute_metrics(proc, GEOMETRY, grid)
    return exam, proc, m, grid


def test_pdf_is_written(tmp_path):
    exam, proc, m, grid = _parts()
    out = report.write_report(tmp_path / "r.pdf", exam, proc, m, GEOMETRY, grid, grid.dwell(proc.samples),
                              metrics.feedback(m, GEOMETRY), reference=m, notes="Press deeper next time.")
    assert out.read_bytes()[:4] == b"%PDF" and out.stat().st_size > 5000


def test_key_rows_show_senior_average_and_never():
    exam, proc, m, grid = _parts()
    rows = {r[0]: r for r in report.key_rows(m, None, GEOMETRY)}
    assert rows["Lump 2: time to first contact"][1] == "never"
    assert rows["Area palpated (both breasts)"][2] == "–"


def test_unwritable_path_gives_friendly_error(tmp_path):
    exam, proc, m, grid = _parts()
    with pytest.raises(ReportError, match="could not be saved"):
        report.write_report(tmp_path / "no_such_folder" / "r.pdf", exam, proc, m, GEOMETRY, grid,
                            grid.dwell(proc.samples), [])
