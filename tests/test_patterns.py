"""Module C search-pattern analysis (api/patterns.py) and path ML (api/ml.py) on synthetic tracks."""

import base64

import numpy as np
import pytest

from api import ml, patterns as P

CENTRES = {"neg_z": np.array([35.0, 140.0, -85.0]), "pos_z": np.array([35.0, 140.0, 90.0])}
RATE = 12.0


def _track(points_xz, dwell_frames=1):
    """Session arrays from a top-view polyline: one finger pressing all along, the other idle."""
    pts = np.repeat(np.asarray(points_xz, dtype=float), dwell_frames, axis=0)
    n = len(pts)
    t = np.arange(n) / RATE
    pos = np.zeros((n, 2, 3))
    pos[:, 1, 0] = pts[:, 0]
    pos[:, 1, 2] = pts[:, 1]
    pos[:, 1, 1] = 120.0
    pos[:, 0, :] = [250.0, 200.0, 0.0]  # left finger parked away from the model
    forces = np.zeros((n, 2))
    forces[:, 1] = 2.0
    return t, pos, forces


def strip_path(n_strips=6, length=120.0, spacing=15.0, centre=CENTRES["pos_z"]):
    """Vertical (head-feet) strips around a breast centre, lawn-mower order."""
    pts = []
    for k in range(n_strips):
        z = centre[2] - spacing * (n_strips - 1) / 2 + k * spacing
        xs = np.linspace(centre[0] - length / 2, centre[0] + length / 2, 40)
        if k % 2:
            xs = xs[::-1]
        pts += [(x, z) for x in xs]
    return pts


def circle_path(radii=(20, 40, 60), centre=CENTRES["pos_z"]):
    pts = []
    for r in radii:
        a = np.linspace(0, 2 * np.pi, 80, endpoint=False)
        pts += [(centre[0] + r * np.sin(th), centre[2] + r * np.cos(th)) for th in a]
    return pts


def radial_path(n_spokes=8, r=65.0, centre=CENTRES["pos_z"]):
    pts = []
    for k in range(n_spokes):
        th = 2 * np.pi * k / n_spokes
        rs = np.linspace(2, r, 30)
        out = [(centre[0] + rr * np.sin(th), centre[2] + rr * np.cos(th)) for rr in rs]
        pts += out + out[::-1]
    return pts


def test_resample_by_arc_length_is_evenly_spaced():
    pts = np.array([[0, 0], [0, 10], [10, 10], [10, 20]], dtype=float)
    r = P.resample_by_arc_length(pts, 2.0)
    d = np.linalg.norm(np.diff(r, axis=0), axis=1)
    assert np.allclose(d, 2.0, atol=1e-6) and len(r) == 15


def test_region_labels_quadrants_and_periphery():
    c = CENTRES["pos_z"]
    pts = np.array([[c[0] - 40, c[2] + 40], [c[0] + 40, c[2] - 40], [c[0], c[2] + 5], [c[0], c[2] + 300]])
    labels, breast = P.region_of(pts, CENTRES)
    assert list(labels) == ["pos_z:upper_outer", "pos_z:lower_inner", "pos_z:centre", P.PERIPHERY]
    assert breast[0] == "pos_z"


def test_region_labels_without_model_are_periphery():
    labels, _ = P.region_of(np.zeros((3, 2)), None)
    assert list(labels) == [P.PERIPHERY] * 3


def test_collapse_and_clean_visits():
    labels = ["a", "a", "b", "a", "a", "a"]
    t = np.arange(6) / 2.0
    visits = P.collapse_runs(labels, t, t)
    assert [v["region"] for v in visits] == ["a", "b", "a"] and visits[0]["n"] == 2
    cleaned = P.clean_visits(visits, min_s=0.25, min_n=3)
    assert [v["region"] for v in cleaned] == ["a"] and cleaned[0]["n"] == 5  # the dropped flicker is not counted


def test_transition_matrix_entropies():
    visits = [{"region": r} for r in "ababab"]
    tm = P.transition_matrix(visits, ["a", "b", "c"])
    assert tm["n_transitions"] == 5
    assert tm["transition_entropy_bits"] == 0.0  # fully predictable
    assert tm["stationary_entropy_bits"] == pytest.approx(1.0, abs=1e-6)
    assert 0 <= tm["stationary_entropy_norm"] <= 1


def test_levenshtein():
    assert P.levenshtein("kitten", "sitting") == 3 and P.levenshtein("", "ab") == 2 and P.levenshtein("abc", "abc") == 0


def test_heading_stats_of_a_straight_line_towards_the_feet():
    pts = np.array([[x, 0.0] for x in np.linspace(0, 100, 50)])
    h = P.heading_stats(pts, None)
    assert h["mean_direction_deg"] == pytest.approx(90.0, abs=1e-6)
    assert h["resultant_length"] == pytest.approx(1.0) and h["axial_resultant_length"] == pytest.approx(1.0)
    assert h["head_feet_share"] == 1.0 and h["reversals"] == 0


def test_pattern_scores_separate_the_three_textbook_patterns():
    labels = {}
    for name, path in (("strip", strip_path()), ("circular", circle_path()), ("radial", radial_path())):
        h = P.heading_stats(np.asarray(path), CENTRES["pos_z"][[0, 2]])
        labels[name] = P.pattern_scores(h)["label"]
    assert labels == {"strip": "strip", "circular": "circular", "radial": "radial"}


def test_analyse_strip_session_end_to_end():
    t, pos, forces = _track(strip_path(), dwell_frames=2)
    out = P.analyse(timestamps=t, positions=pos, forces=forces, sites=[], centres=CENTRES)
    assert out["source"] == "contact" and out["overall"]["breast"] == "pos_z"
    assert out["overall"]["pattern"]["label"] == "strip"
    assert out["transitions"]["n_transitions"] > 0 and out["region_string"]
    assert [p["name"] for p in out["phases"]] == ["early", "middle", "late"]
    assert len(out["episodes"]) >= 1 and out["episodes"][0]["index"] == 1
    assert set(out["per_breast"]) == {"pos_z"}


def test_analyse_falls_back_to_motion_when_force_is_dead():
    t, pos, forces = _track(circle_path())
    forces[:] = 0.0
    out = P.analyse(timestamps=t, positions=pos, forces=forces, sites=[], centres=CENTRES)
    assert out["source"] == "motion" and out["n_active_frames"] > 0
    assert any("force channel" in n for n in out["notes"])


def test_analyse_handles_empty_contact_without_model():
    t, pos, forces = _track([(0.0, 0.0)] * 20)
    forces[:] = 0.0
    out = P.analyse(timestamps=t, positions=pos, forces=forces, sites=[], centres=None)
    assert out["n_active_frames"] == 0 and out["episodes"] == [] and out["overall"] == {}


def test_rasterise_and_png():
    pts = np.array([[0.0, 120.0, -100.0], [50.0, 120.0, 100.0]])
    img = P.rasterise(pts, None, "top", 32)
    assert img.shape == (32, 32) and img.max() == pytest.approx(1.0) and (img > 0).sum() > 10
    png = P.png_bytes(img)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert base64.b64decode(P.png_b64(img)) == png


def test_windows_follow_ding_stride():
    n = 12 * 30  # 30 s of active frames
    idx = np.arange(n)
    t = idx / RATE
    w = ml.windows(idx, t, RATE)
    assert len(w) >= 6
    starts = [t[idx[a]] for a, _ in w]
    assert np.allclose(np.diff(starts), ml.WINDOW_S * ml.WINDOW_STRIDE, atol=0.1)
    assert all(t[idx[b - 1]] - t[idx[a]] <= ml.WINDOW_S for a, b in w)


def test_window_image_is_centred_binary_three_views():
    pts = np.array([[x, 120.0, 0.0] for x in np.linspace(-20, 20, 30)])
    img = ml.window_image(pts)
    assert img.shape == (3, ml.MOTIF_SIZE, ml.MOTIF_SIZE) and set(np.unique(img)) <= {0.0, 1.0}
    assert img[0][:, ml.MOTIF_SIZE // 2].sum() > 10  # a vertical line through the middle of the top view


def test_dtw_identity_and_shift():
    a = np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]])
    assert ml.dtw(a, a) == 0.0
    assert ml.dtw(a, a + [0.0, 3.0]) == pytest.approx(3.0 * 3 / 6)


def test_mds_recovers_distances():
    pts = np.array([[0, 0], [3, 0], [0, 4]], dtype=float)
    D = np.linalg.norm(pts[:, None] - pts[None], axis=2)
    xy = ml.mds_2d(D)
    D2 = np.linalg.norm(xy[:, None] - xy[None], axis=2)
    assert np.allclose(D, D2, atol=1e-6)


def test_analyse_sessions_with_pca(monkeypatch):
    monkeypatch.setenv("PALPATION_NO_TORCH", "1")
    inputs = []
    for k, path in enumerate((strip_path(), circle_path(), radial_path(), strip_path(n_strips=4))):
        t, pos, forces = _track(path, dwell_frames=3)
        pat = P.analyse(timestamps=t, positions=pos, forces=forces, sites=[], centres=CENTRES)
        inputs.append({"session_id": f"S{k}", "timestamps": t, "positions": pos, "forces": forces, "centres": CENTRES, "region_string": pat["region_string"]})
    out = ml.analyse_sessions(inputs)
    assert out["session_ids"] == ["S0", "S1", "S2", "S3"]
    assert out["motifs"]["embedding"]["method"] == "pca" and out["motifs"]["n_windows"] >= 4
    assert set(out["methods"]) == {"motif", "shape", "path", "sequence"}
    for m in out["methods"].values():
        D = np.asarray(m["distances"])
        assert D.shape == (4, 4) and np.allclose(D, D.T) and np.allclose(np.diag(D), 0)
        assert set(m["clusters"]) == set(out["session_ids"]) and len(m["nearest"]["S0"]) == 3


@pytest.mark.skipif(not ml.torch_available(), reason="PyTorch not installed")
def test_cae_embedding_runs(monkeypatch):
    monkeypatch.setattr(ml, "CAE_EPOCHS", 2)
    imgs = np.random.default_rng(0).random((20, 3, 32, 32)).round()
    Z, info = ml.embed_cae(imgs, epochs=2)
    assert Z.shape == (20, ml.CAE_LATENT) and info["method"] == "cae"


def _synthetic_model(centre=(35.0, 100.0, 90.0), radius=60.0, height=60.0, rim_y=100.0):
    """A flat chest wall at ``rim_y`` with one cone-shaped mound; all vertices on the top surface."""
    xs = np.arange(-120, 200, 5.0)
    zs = np.arange(-60, 240, 5.0)
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    r = np.hypot(X - centre[0], Z - centre[2])
    Y = rim_y + np.where(r < radius, height * (1 - r / radius), 0.0)
    V = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    region = (r < radius).ravel()
    top = np.ones(len(V), dtype=bool)
    return V, region, top


def test_under_mound_mask_marks_low_inferior_contacts_only():
    from api import analysis as A

    V, region, top = _synthetic_model()
    c = (35.0, 90.0)
    # frames: on top at the apex, pressed deep at the apex, under the inferior fold, low on the superior side, off the model
    pts = np.array([[c[0], 150.0, c[1]], [c[0], 110.0, c[1]], [c[0] + 40.0, 98.0, c[1]], [c[0] - 40.0, 98.0, c[1]], [c[0] + 150.0, 98.0, c[1]]])
    n = len(pts)
    pos = np.zeros((n, 2, 3))
    pos[:, 1, :] = pts
    pos[:, 0, :] = [250.0, 200.0, 0.0]
    forces = np.zeros((n, 2))
    forces[:, 1] = 2.0
    under = A.under_mound_mask(pos, forces, V, top, region)
    assert under[:, 1].tolist() == [False, False, True, False, False]
    assert not under[:, 0].any()
    forces[:, 1] = 0.0
    assert not A.under_mound_mask(pos, forces, V, top, region).any()  # no contact, nothing under
    assert not A.under_mound_mask(pos, forces, None, None, None).any()  # no model, nothing under


def test_region_of_under_override_and_time_under_mound():
    from api import analysis as A

    pts = np.array([[CENTRES["pos_z"][0] + 40, CENTRES["pos_z"][2]], [CENTRES["pos_z"][0] + 40, CENTRES["pos_z"][2]]])
    labels, breast = P.region_of(pts, CENTRES, np.array([True, False]))
    assert list(labels) == ["pos_z:under", "pos_z:lower_inner"] and list(breast) == ["pos_z", "pos_z"]
    assert P._short("pos_z:under") == "LU"
    t = np.arange(4) / 12.0
    pos = np.zeros((4, 2, 3))
    pos[:, 1, :] = [CENTRES["pos_z"][0] + 40, 98.0, CENTRES["pos_z"][2]]
    under = np.zeros((4, 2), dtype=bool)
    under[1:3, 1] = True
    out = A.time_under_mound(pos, under, t, CENTRES)
    assert out["pos_z"] == pytest.approx(2 / 12.0) and out["neg_z"] == 0.0
