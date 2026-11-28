"""Module C (analysis): moments the examiner was probably feeling *under* a breast, ported from Carla's prototype.

The 3D model is rigid, but in the lab the examiner lifts the breast to feel the fold underneath it
(the inframammary fold). The tracked fingertip then sits where the model's mound would be. A touching
moment counts as "under" when, in this recording's model position (model_fit.py), the fingertip
- is within UNDER_FOOTPRINT_MM of the mound in the top view,
- is no higher than the chest wall just outside the mound, plus UNDER_RIM_MARGIN_MM, and
- is at least UNDER_INFERIOR_MM towards the feet from the middle of that mound.
Pressing on top of the silicone flattens it by several centimetres, so height alone would not do; the
"towards the feet" test keeps deep presses on the upper slope out. This is an estimate to check
against the videos, and needs the 3D model (scripts/make_mesh.py).
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config


@lru_cache(maxsize=2)
def _model(path: str, mtime: float):
    """Mound and rim (chest wall around it) vertices of the model's top surface, and each mound's middle."""
    data = json.loads(Path(path).read_text())
    if "top_surface" not in data or "breast_region" not in data:
        return None
    v = np.asarray(data["vertices"], float)
    top, region = np.asarray(data["top_surface"], bool), np.asarray(data["breast_region"], bool)
    mound, rim = v[top & region], v[top & ~region]
    if len(mound) < 10 or len(rim) < 10:
        return None
    middles = {key: mound[side].mean(axis=0) for key, side in (("negZ", mound[:, 2] < 0), ("posZ", mound[:, 2] >= 0))
               if side.sum() >= 10}
    return mound, rim, middles


def model():
    path = config.MODEL_DIR / config.MESH_FILE
    return _model(str(path), path.stat().st_mtime) if path.is_file() else None


def under_mask(samples: pd.DataFrame, offset) -> np.ndarray | None:
    """[rows, 2 fingers] True where that finger is touching and estimated to be under a breast.
    `offset` is this recording's model shift (model_fit.fit_offset). None without the 3D model."""
    m = model()
    if m is None:
        return None
    from scipy.spatial import cKDTree
    mound, rim, middles = m
    shift = np.asarray(offset, float)
    mound, rim = mound + shift, rim + shift
    keys = list(middles)
    centres = np.stack([middles[k] for k in keys]) + shift
    mound_tree, rim_tree = cKDTree(mound[:, [0, 2]]), cKDTree(rim[:, [0, 2]])
    out = np.zeros((len(samples), 2), bool)
    for f, h in enumerate((1, 2)):
        touching = samples[f"contact{h}"].to_numpy(bool)
        if not touching.any():
            continue
        p = samples.loc[touching, [f"x{h}", f"y{h}", f"z{h}"]].to_numpy(float)
        d_mound, _ = mound_tree.query(p[:, [0, 2]])
        _, i_rim = rim_tree.query(p[:, [0, 2]])
        near = centres[np.linalg.norm(p[:, None, [0, 2]] - centres[None, :, [0, 2]], axis=2).argmin(axis=1)]
        out[touching, f] = ((d_mound <= config.UNDER_FOOTPRINT_MM)
                            & (p[:, 1] - rim[i_rim, 1] <= config.UNDER_RIM_MARGIN_MM)
                            & (p[:, 0] - near[:, 0] >= config.UNDER_INFERIOR_MM))
    return out


def time_under(samples: pd.DataFrame, under: np.ndarray | None, breasts) -> dict[str, float]:
    """Seconds with a finger under each breast (keys of the geometry), counted once when both are."""
    out = {k: float("nan") if under is None else 0.0 for k in breasts}
    if under is None or not under.any():
        return out
    rows = under.any(axis=1)
    finger = under.argmax(axis=1)[rows] + 1
    x = np.where(finger == 1, samples["x1"].to_numpy()[rows], samples["x2"].to_numpy()[rows])
    z = np.where(finger == 1, samples["z1"].to_numpy()[rows], samples["z2"].to_numpy()[rows])
    keys = list(breasts)
    dist = np.stack([np.hypot(x - b.centre_x, z - b.centre_z) for b in breasts.values()], axis=1)
    dt = samples["dt"].to_numpy()[rows]
    for k, w in zip(dist.argmin(axis=1), dt):
        out[keys[k]] += float(w)
    return out
