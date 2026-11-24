import numpy as np
import pandas as pd

from palpation import analysis, io, metrics, processing, technique
from tests.helpers import GEOMETRY, make_exam, make_samples, raster


def _run(points, force=1.0):
    proc = processing.process(make_exam(make_samples(points, force)), GEOMETRY)
    grid = metrics.CoverageGrid(GEOMETRY)
    return proc, grid, metrics.compute_metrics(proc, GEOMETRY, grid)


def test_path_length_counts_travel_while_touching():
    proc, _, m = _run([(0, 80 + i) for i in range(41)])          # 40 mm in 1 mm steps
    assert abs(m["path_m"] - 0.040) < 1e-6


def test_tracker_jumps_are_not_travel():
    proc, _, m = _run([(0, 80), (0, 81), (0, 200), (0, 201)])
    assert m["path_m"] < 0.005


def test_coverage_curve_rises_to_final_coverage():
    proc, grid, m = _run(raster(-40, 40, 70, 130))
    first = grid.first_touch(proc.samples)
    t, pct = technique.coverage_curve(first, grid.any_breast, 0.0, proc.duration)
    assert np.all(np.diff(pct) >= 0)
    assert abs(pct[-1] - m["coverage_total_pct"]) < 0.5
    assert 0 < m["t50_s"] < m["t90_s"] <= proc.duration


def test_one_sided_exam_fails_both_breasts_check():
    _, _, m = _run(raster(-40, 40, 70, 130))
    checks = {c.label: c for c in technique.checklist(m, GEOMETRY)}
    assert len(checks) == 6
    assert not checks["Both breasts examined"].passed
    assert m["side_posZ_pct"] == 100.0


def test_no_contact_gives_one_failed_check():
    _, _, m = _run([(0, 100)] * 30, force=0.0)
    assert [c.passed for c in technique.checklist(m, GEOMETRY)] == [False]


def test_catalogue_has_technique_measures():
    keys = {i.key for i in metrics.metric_catalogue(GEOMETRY) if i.group == "Technique"}
    assert {"coverage_per_min", "revisit_pct", "press_hop_mm", "side_negZ_pct"} <= keys


def test_styles_groups_every_usable_exam():
    rng = np.random.default_rng(1)
    rows = [{"exam_id": f"ID{i:03d}", "n_presses": 50 if i else 2,
             **{k: rng.normal(10 + 5 * (i % 3), 1) for k in analysis.STYLE_FEATURES}} for i in range(12)]
    out = analysis.styles(pd.DataFrame(rows), k=3)
    assert out["leftOut"] == ["ID000"]
    assert sorted(sum((g["members"] for g in out["groups"]), [])) == [f"ID{i:03d}" for i in range(1, 12)]
    assert len(out["points"]) == 11 and len(out["explained"]) == 2


def test_rank_of_counts_from_the_top():
    table = pd.DataFrame({"exam_id": ["a", "b", "c"], "v": [1.0, 3.0, 2.0]})
    assert analysis.rank_of(table, "c", "v")["rank"] == 2


def test_events_load_and_move_onto_exam_clock(tmp_path):
    (tmp_path / "events.csv").write_text(
        "subject,sensor_time_s,event,side,location,note\n"
        "ID901,12.5,lump_reported,L,2 o'clock,felt it\nID901,x,exam_end,,,\n")
    events = io.load_events(tmp_path)["ID901"]
    assert len(events) == 1 and events[0]["where"] == "left breast, 2 o'clock"
    samples = pd.DataFrame({"t_raw": [10.0, 11.0, 20.0], "t": [0.0, 1.0, 10.0]})
    assert analysis.exam_events(events, samples)[0]["time"] == 2.5
