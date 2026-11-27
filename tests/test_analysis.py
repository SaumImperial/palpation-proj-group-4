"""Modules B and C: cleaning, presses, the measures and the checklist."""

import math

from api import config
from api.analysis import metrics, technique
from api.data import io
from api.processing import process


def _exam(data_folder):
    d = io.load_dataset(data_folder, "raw")
    return d.exams[0], d.geometry


def test_processing_finds_one_press_per_second(data_folder):
    exam, geometry = _exam(data_folder)
    proc = process(exam, geometry)
    assert proc.samples["t"].iloc[0] == 0                       # every examination's clock starts at 0
    # the synthetic finger presses for half of every second after the 8 s rest (40 s recording)
    assert 28 <= len(proc.presses) <= 33
    assert all(p.hand == 1 for p in proc.presses)              # only the left finger pressed


def test_trim_cuts_the_waiting_time(data_folder):
    exam, geometry = _exam(data_folder)
    full, trimmed = process(exam, geometry), process(exam, geometry, trim=True)
    assert trimmed.duration < full.duration - 5                 # the 8 s rest at the start is gone


def test_measures_are_in_range(data_folder):
    exam, geometry = _exam(data_folder)
    m = metrics.compute_metrics(process(exam, geometry), geometry)
    keys = {i.key for i in metrics.metric_catalogue(geometry)}
    assert keys <= set(m)                                       # every catalogued measure is computed
    assert 0 < m["coverage_total_pct"] <= 100
    assert m["coverage_negZ_pct"] > m["coverage_posZ_pct"]      # it only examined the right breast (negZ)
    assert math.isclose(m["light_pct"] + m["medium_pct"] + m["deep_pct"], 100, abs_tol=0.5)
    assert m["peak_force"] < config.FORCE_SPIKE_N


def test_checklist_has_six_points_and_fails_the_unexamined_breast(data_folder):
    exam, geometry = _exam(data_folder)
    checks = technique.checklist(metrics.compute_metrics(process(exam, geometry), geometry), geometry)
    assert len(checks) == 6
    both = next(c for c in checks if c.label == "Both breasts examined")
    assert not both.passed
