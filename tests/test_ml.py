"""The ML parts: route model, stroke types, expert vs novice classifier and the transcript checks."""

import numpy as np
import pandas as pd

from api import config
from api.analysis import metrics
from api.ml import route_model as rm, skill, strokes, transcript_check as tc

from .conftest import RATE_HZ, REST_S
from .helpers import load, strips, trace


# route model

def _trained(tmp_path):
    d, procs = load(tmp_path / "data", {f"ID30{i}": trace(strips(55, 135)) for i in range(3)})
    grid = metrics.CoverageGrid(d.geometry)
    table = pd.DataFrame([metrics.table_row(e, metrics.compute_metrics(procs[e.exam_id], d.geometry, grid)) for e in d.exams])
    table["n_presses"] = 50                                   # one long sweep counts as a single press
    return rm.train(procs, d.geometry, table, check=False), d.geometry


def test_frame_round_trip_and_outer_is_positive(tmp_path):
    _, geometry = _trained(tmp_path)
    f = rm.Frame.of(geometry, "posZ")
    u, v = f.to_rel(10.0, 140.0)
    assert v > 0 and np.allclose(f.to_mm(u, v), (10.0, 140.0))
    assert rm.Frame.of(geometry, "negZ").to_rel(16.0, -160.0)[1] > 0     # the other breast's outer side too


def test_model_plans_a_route_that_covers_a_new_patient(tmp_path):
    model, geometry = _trained(tmp_path)
    assert set(model.hop_mm) == set(range(rm.SECTORS))
    bigger = rm.patient(geometry, {"radius": 80})
    route = rm.plan(model, bigger, target=0.9)
    assert route["coverage_pct"] >= 90 and route["steps"] > 10
    assert set(route["breast"]) == {"negZ", "posZ"}
    for x, z, b in zip(route["x"], route["z"], route["breast"]):
        br = bigger.breasts[b]
        assert np.hypot(x - br.centre_x, z - br.centre_z) <= br.radius + 1e-6


def test_save_and_load(tmp_path):
    model, _ = _trained(tmp_path)
    model.save(tmp_path / "model")
    again = rm.load(tmp_path / "model")
    assert again is not None and again.hop_mm == model.hop_mm
    assert rm.load(tmp_path / "missing") is None


# stroke types

def _moves(kind, n, seed):
    """n pieces of one kind of movement over the left breast, in one continuous run."""
    rng = np.random.default_rng(seed)
    rows, pts = config.STROKE_ROWS, []
    for _ in range(n):
        x0, z0 = rng.uniform(-20, 25), rng.uniform(80, 110)
        k = np.arange(rows)
        if kind == "circle":
            a = 2 * np.pi * 2 * k / rows
            pts += list(zip(x0 + 8 * np.cos(a), z0 + 8 * np.sin(a)))
        elif kind == "sweep":
            pts += list(zip(x0 - 30 + 60 * k / rows, z0 + 0 * k))
        else:
            pts += list(zip(x0 + rng.normal(0, 0.3, rows), z0 + rng.normal(0, 0.3, rows)))
    return pts


def test_three_kinds_of_movement_end_up_in_different_groups(tmp_path):
    recs = {f"ID3{j}{r}": trace(_moves(kind, 15, j * 10 + r))
            for j, kind in enumerate(("circle", "sweep", "still")) for r in range(2)}
    d, procs = load(tmp_path / "data", recs)
    r = strokes.stroke_types(procs, d.geometry)
    assert r["pieces"] >= 80 and len(r["types"]) >= 3
    top = {e: max(m, key=m.get) for e, m in r["mix"].items()}
    assert top["ID300"] == top["ID301"] and top["ID310"] == top["ID311"] and top["ID320"] == top["ID321"]
    assert len({top["ID300"], top["ID310"], top["ID320"]}) == 3
    assert {t["id"]: t["name"] for t in r["types"]}[top["ID320"]] == "Pressing in one spot"
    assert {m["method"] for m in r["methods"]} == {"Shape measures", "Grid + POD", "Both together"}


def test_too_little_movement_gives_no_types(tmp_path):
    d, procs = load(tmp_path / "data", {"ID301": trace([(3, 95)] * 10)})
    assert strokes.stroke_types(procs, d.geometry)["types"] == []


# expert vs novice

def _frame(levels, seed=0, signal=True):
    rng = np.random.default_rng(seed)
    rows = []
    for i, lvl in enumerate(levels):
        row = {"exam_id": f"ID{i:03d}", "participant_id": f"P{i:03d}", "level": lvl}
        for m in skill.MEASURES:
            row[m] = rng.normal(50, 10)
        if signal:
            row["coverage_total_pct"] = rng.normal(90 if lvl == "senior" else 60, 5)
        rows.append(row)
    mix = {r["exam_id"]: {"0": 70 if (signal and r["level"] == "senior") else 30, "1": 10} for r in rows}
    types = [{"id": 0, "name": "Firm circling"}, {"id": 1, "name": "Pressing in one spot"}]
    return skill.feature_frame(pd.DataFrame(rows), {"types": types, "mix": mix})


def test_waits_for_experience_levels():
    frame, names = _frame(["TODO"] * 14)
    r = skill.evaluate(frame, names, shuffles=5)
    assert not r["ready"] and "junior" in r["reason"] and len(r["features"]) == len(skill.MEASURES) + 2


def test_finds_a_real_difference_and_passes_the_permutation_test():
    frame, names = _frame(["junior", "senior"] * 7)
    r = skill.evaluate(frame, names, shuffles=40)
    main = r["compared"]["Logistic regression, all features"]
    assert r["ready"] and main["balanced_accuracy"] >= 0.85 and main["tested"] == 14
    assert r["permutation_p"] < 0.05


def test_no_difference_is_not_claimed():
    frame, names = _frame(["junior", "senior"] * 7, seed=3, signal=False)
    assert skill.evaluate(frame, names, shuffles=40)["permutation_p"] > 0.05


# transcript checks

def test_transcript_check_finds_the_side_switch(tmp_path):
    left = strips(70, 120)
    right = [(x + 13, -z - 17) for x, z in left]               # the same strips on the right breast
    d, procs = load(tmp_path / "data", {"ID301": trace(left + right)})
    proc = procs["ID301"]
    switch_t = float(proc.samples["t_raw"].iloc[int(REST_S * RATE_HZ) + len(left)])
    events = {"ID301": [{"time": switch_t, "kind": "side_switch", "label": "", "where": "", "note": ""},
                        {"time": 20.0, "kind": "lump_reported", "label": "", "where": "", "note": ""}]}
    r = tc.transcript_check(procs, events, shuffles=20)
    assert r["side_switches"] == 1 and r["side_switch_median_error_s"] < 2
    assert r["lump_reports"] == 1 and {s["signal"] for s in r["signals"]} == set(tc.SIGNALS)
