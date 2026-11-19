import numpy as np

from app.analysis import baseline as analysis
from app.data.models import Lump


def _data(n=120, fs=12.0):
    t = np.arange(n) / fs
    forces = np.zeros((n, 2))
    forces[10:34, 1] = 1.0  # light, 2 s
    forces[40:64, 1] = 2.0  # medium, 2 s
    forces[70:82, 0] = 4.0  # deep, 1 s (left finger)
    pos = np.zeros((n, 2, 3))
    pos[:, :, 1] = 100.0
    pos[10:34, 1, :] = [-20.0, 100.0, 100.0]  # upper outer of the +z breast (centre at x=0, z=90)
    pos[40:64, 1, :] = [20.0, 100.0, 80.0]  # lower inner
    pos[70:82, 0, :] = [-20.0, 100.0, -100.0]  # upper outer of the -z breast (centre z=-90)
    return t, pos, forces


def test_time_per_band_and_pressure_stats():
    t, pos, forces = _data()
    bands = {b["band"]: b["time_s"] for b in analysis.time_per_pressure_band(forces, t)}
    assert abs(bands["light"] - 2.0) < 0.1 and abs(bands["medium"] - 2.0) < 0.1 and abs(bands["deep"] - 1.0) < 0.1
    mean, peak = analysis.pressure_stats(forces)
    assert peak == 4.0 and 1.0 < mean < 4.0


def test_quadrants_from_breast_centres():
    t, pos, forces = _data()
    centres = {"neg_z": np.array([0.0, 120.0, -90.0]), "pos_z": np.array([0.0, 120.0, 90.0])}
    quad, method = analysis.time_per_quadrant(pos, forces, t, centres)
    assert abs(quad["upper_outer"] - 3.0) < 0.15  # 2 s right finger + 1 s left finger
    assert abs(quad["lower_inner"] - 2.0) < 0.1
    assert quad["upper_inner"] == 0.0 and quad["lower_outer"] == 0.0
    assert "centroid" in method
    none, method = analysis.time_per_quadrant(pos, forces, t, None)
    assert set(none.values()) == {0.0} and "nipple" in method


def test_area_with_and_without_model():
    t, pos, forces = _data()
    pts = analysis.contact_points(pos, forces)
    assert pts.shape == (60, 3)
    verts = np.array([[-20.0, 100.0, 100.0], [20.0, 100.0, 80.0], [60.0, 100.0, 60.0], [0.0, 100.0, 0.0]])
    region = np.array([1, 1, 1, 0])
    pct, method = analysis.area_palpated_pct(pts, verts, region)
    assert abs(pct - 100 * 2 / 3) < 1e-6 and "model" in method
    pct2, method2 = analysis.area_palpated_pct(pts, None, None)
    assert 0 < pct2 <= 100 and "no model" in method2
    assert analysis.area_palpated_pct(np.zeros((0, 3)), None, None)[0] == 0.0


def test_lump_contacts_and_report():
    t, pos, forces = _data()
    lumps = [Lump("L1", (-20.0, 100.0, 100.0), 5.0), Lump("L2", (300.0, 0.0, 0.0), 5.0)]
    lc = analysis.lump_contacts(pos, forces, t, lumps)
    assert lc[0]["lump_id"] == "L1" and abs(lc[0]["time_near_lump_s"] - 2.0) < 0.1 and abs(lc[0]["time_to_first_contact_s"] - t[10]) < 1e-9
    assert lc[1]["time_near_lump_s"] == 0.0 and lc[1]["time_to_first_contact_s"] is None
    rep = analysis.session_report("S", timestamps=t, positions=pos, forces=forces, lumps=lumps)
    assert set(rep["time_per_quadrant_s"]) == set(analysis.QUADRANTS) and rep["pressure_units"] == "N"
    assert any("lumps" not in n for n in rep["notes"]) and rep["duration_s"] > 9


def test_pressure_summary():
    t, pos, forces = _data()
    ps = analysis.pressure_summary(forces, t)
    o = ps["overall"]
    assert o["max"] == 4.0 and o["median"] <= o["p90"] <= o["max"] and o["mean"] > 0
    assert abs(o["contact_time_s"] - 5.0) < 0.15 and 0 < o["contact_share"] < 1
    assert ps["per_finger"]["left"]["max"] == 4.0 and ps["per_finger"]["right"]["max"] == 2.0
    assert ps["per_finger"]["right"]["impulse_ns"] > ps["per_finger"]["left"]["impulse_ns"]  # 2 s@1 N + 2 s@2 N vs 1 s@4 N
    rep = analysis.session_report("S", timestamps=t, positions=pos, forces=forces)
    assert rep["pressure"]["overall"]["max"] == 4.0
    row = analysis.session_features(rep, {}, {})
    assert row["median_pressure"] > 0 and row["left_mean_pressure"] == 4.0 and 0 < row["contact_share"] < 1


def test_features_and_group_stats():
    t, pos, forces = _data()
    rep = analysis.session_report("S1", timestamps=t, positions=pos, forces=forces)
    row = analysis.session_features(rep, {"n_sites": 3, "sites_per_min": 18.0, "mean_dwell_s": 1.5}, {"participant_id": "P1", "role": "student", "experience_level": "novice", "has_pressure_pad": True})
    assert set(analysis.FEATURE_NAMES) <= set(row) and abs(row["light_frac"] + row["medium_frac"] + row["deep_frac"] - 1) < 1e-6
    row2 = dict(row, session_id="S2", experience_level="expert", mean_pressure=3.0, has_pressure_pad=False)
    groups = analysis.group_stats([row, row2, dict(row2, session_id="S3", mean_pressure=1.0)], "experience_level")
    assert [g["group"] for g in groups] == ["expert", "novice"]
    expert = groups[0]
    assert expert["n"] == 2 and expert["means"]["mean_pressure"] == 2.0 and expert["sds"]["mean_pressure"] > 1.0
    assert groups[1]["sds"]["mean_pressure"] == 0.0
    pad = analysis.group_stats([row, row2], "has_pressure_pad")
    assert [g["group"] for g in pad] == ["no pad", "pad"]
    import pytest

    with pytest.raises(ValueError):
        analysis.group_stats([row], "date")
