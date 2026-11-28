"""Search path measures: the ideal strips, direction shares, path efficiency, Frechet and DTW."""

import math

import numpy as np

from api.analysis import metrics, pathing, technique

from .helpers import load, presses, strips, trace


def _measures(tmp_path, points, force=1.0):
    d, procs = load(tmp_path / "data", {"ID301": trace(points, force)})
    proc = procs["ID301"]
    return proc, d.geometry, metrics.compute_metrics(proc, d.geometry)


def test_ideal_route_covers_both_breasts_in_10mm_lanes(tmp_path):
    d, _ = load(tmp_path / "data", {"ID301": trace(strips(70, 120))})
    route = pathing.ideal_route(metrics.CoverageGrid(d.geometry), d.geometry)
    assert set(route.breast) == {"negZ", "posZ"}
    lanes = np.unique(np.round(route.z[route.breast == "posZ"], 3))
    assert np.allclose(np.diff(np.sort(lanes)), 10.0)
    assert route.z[route.breast == "posZ"][0] == lanes.max()            # starts at the outer edge


def test_up_and_down_presses_are_vertical_strips(tmp_path):
    pts = [(x, z) for z in (85, 95, 105) for x in (range(-37, 44, 10) if z != 95 else range(43, -38, -10))]
    _, _, m = _measures(tmp_path, *presses(pts))
    assert m["vertical_share_pct"] > 80


def test_too_few_moves_have_no_direction_shares(tmp_path):
    _, _, m = _measures(tmp_path, *presses([(3, 85), (3, 95)]))
    assert math.isnan(m["vertical_share_pct"]) and math.isnan(m["radial_share_pct"])


def test_efficiency_needs_travel_and_is_capped(tmp_path):
    _, _, still = _measures(tmp_path / "a", [(3, 95)] * 30)
    assert math.isnan(still["path_efficiency_pct"])
    _, _, sweep = _measures(tmp_path / "b", strips(50, 140))
    assert 0 < sweep["path_efficiency_pct"] <= 100


def test_frechet_and_dtw_are_zero_for_the_same_path_and_grow_with_offset():
    a = pathing.resample(np.arange(0, 50.0), np.zeros(50), 30)
    assert pathing.frechet(a, a) == 0 and pathing.dtw(a, a) == 0
    b = a + [0, 5]
    assert abs(pathing.frechet(a, b) - 5) < 1e-9 and abs(pathing.dtw(a, b) - 5) < 1e-9


def test_resample_is_even_along_the_path():
    pts = pathing.resample(np.array([0.0, 10, 10]), np.array([0.0, 0, 10]), 5)
    assert np.allclose(np.hypot(*np.diff(pts, axis=0).T), 5)


def test_steady_force_varies_less_than_a_wobbly_one(tmp_path):
    pts = strips(70, 120)
    steady, _, _ = _measures(tmp_path / "a", pts, 1.0)
    wobbly, _, _ = _measures(tmp_path / "b", pts, 1.0 + 0.8 * np.sin(np.arange(len(pts))))
    assert technique.steadiness(steady.samples)["force_cv_pct"] < technique.steadiness(wobbly.samples)["force_cv_pct"]


def test_learnt_route_follows_the_common_moves(tmp_path):
    d, _ = load(tmp_path / "data", {"ID301": trace(strips(70, 120))})
    seqs = [["posZ:00", "posZ:01", "posZ:02"], ["posZ:00", "posZ:01", "posZ:02"], ["posZ:02", "posZ:00"]]
    route = pathing.learn_route(seqs, d.geometry)
    assert route["zones"] == ["posZ:00", "posZ:01", "posZ:02"] and len(route["x"]) == 3


def _grid(tmp_path):
    d, _ = load(tmp_path / "data", {"ID301": trace(strips(70, 120))})
    return d.geometry, metrics.CoverageGrid(d.geometry)


def test_drawing_the_ideal_strips_scores_like_the_ideal(tmp_path):
    geometry, grid = _grid(tmp_path)
    ideal = grid.ideal
    strokes = [(ideal.x[ideal.breast == k], ideal.z[ideal.breast == k]) for k in ("negZ", "posZ")]
    s = pathing.score_drawn(strokes, geometry, grid, compare=ideal)
    assert s["strokes"] == 2 and s["coverage_pct"] > 95
    assert s["pattern"] == "strip" and s["efficiency_pct"] > 90        # the same label as for a recording
    assert s["dtw_ideal_mm"] < 3 and s["dtw_model_mm"] < 3
    m = s["map"]
    assert len(m["cells"]) == m["nx"] * m["nz"] and set(m["cells"]) <= {"0", "1", "2"}


def test_one_short_stroke_covers_little_and_has_no_pattern(tmp_path):
    geometry, grid = _grid(tmp_path)
    s = pathing.score_drawn([(np.array([0.0, 20.0]), np.array([95.0, 95.0]))], geometry, grid)
    assert 0 < s["coverage_pct"] < 5 and s["coverage_by_breast"]["negZ"] == 0
    assert s["pattern"] == "too short" and math.isnan(s["efficiency_pct"])
    assert math.isnan(s["dtw_model_mm"])                       # no model route to compare with


def test_nothing_drawn(tmp_path):
    geometry, grid = _grid(tmp_path)
    assert pathing.score_drawn([], geometry, grid) == {"strokes": 0}
