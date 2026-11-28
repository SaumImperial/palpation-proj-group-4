"""Module C: the 'under the breast' estimate (analysis/under.py) against a tiny made-up model."""

import json

import numpy as np
import pandas as pd

from api import config
from api.analysis import under


def _model(folder):
    """A mound 60 mm high and 50 mm across round (x=16, z=-112), on a flat chest wall at y=20."""
    a, r = np.meshgrid(np.linspace(0, 2 * np.pi, 24, endpoint=False), np.linspace(0, 50, 8))
    mound = np.stack([16 + r.ravel() * np.cos(a.ravel()), 80 - 0.012 * r.ravel() ** 2, -112 + r.ravel() * np.sin(a.ravel())], 1)
    a, r = np.meshgrid(np.linspace(0, 2 * np.pi, 24, endpoint=False), np.linspace(55, 90, 6))
    rim = np.stack([16 + r.ravel() * np.cos(a.ravel()), np.full(r.size, 20.0), -112 + r.ravel() * np.sin(a.ravel())], 1)
    v = np.concatenate([mound, rim])
    (folder / config.MESH_FILE).write_text(json.dumps({
        "vertices": v.tolist(), "faces": [], "top_surface": [True] * len(v),
        "breast_region": [True] * len(mound) + [False] * len(rim)}))


def _samples(points):
    n = len(points)
    df = pd.DataFrame({"t": np.arange(n) / 12, "dt": np.full(n, 1 / 12)})
    for h in (1, 2):
        p = np.asarray(points if h == 1 else [[300, 40, 0]] * n, float)
        df[f"x{h}"], df[f"y{h}"], df[f"z{h}"] = p[:, 0], p[:, 1], p[:, 2]
        df[f"contact{h}"] = h == 1
    return df


def test_a_finger_inside_the_lower_mound_is_under_the_breast(tmp_path, monkeypatch):
    _model(tmp_path)
    monkeypatch.setattr(config, "MODEL_DIR", tmp_path)
    samples = _samples([
        [16 + 40, 15, -112],     # towards the feet, below the chest wall: lifting the breast
        [16 - 40, 15, -112],     # towards the head: not the fold under the breast
        [16 + 40, 70, -112],     # towards the feet but on top of the mound
    ])
    mask = under.under_mask(samples, [0, 0, 0])
    assert mask[:, 0].tolist() == [True, False, False] and not mask[:, 1].any()
    # the model sat 30 mm further towards the feet in this recording: the point is now level with its middle
    assert not under.under_mask(samples, [30, 0, 0])[0, 0]


def test_no_model_means_no_estimate(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODEL_DIR", tmp_path)
    assert under.under_mask(_samples([[0, 0, 0]]), [0, 0, 0]) is None
