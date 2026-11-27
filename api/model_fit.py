"""Where the breast model sat in each recording, for the 3D view.

The model (or the tracker's transmitter) was not in exactly the same place in every recording:
refitting moves it by up to about 18 mm. For one recording this fits a shift of the model surface
to the firm presses (translation-only ICP, best 80 % of points), as Carla's fit_session_offsets.py did.
Display only: the measures do not use it.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import config


@lru_cache(maxsize=2)
def _mesh_tree(path: str, mtime: float):
    from scipy.spatial import cKDTree
    vertices = np.asarray(json.loads(Path(path).read_text())["vertices"], dtype=float)
    return vertices, cKDTree(vertices)


def fit_offset(samples) -> dict:
    """{"offset": [dx, dy, dz] to add to the model's vertices, "residual": median mm after, "points": n}."""
    path = config.MODEL_DIR / config.MESH_FILE
    if not path.is_file():
        return {"offset": [0.0, 0.0, 0.0], "residual": None, "points": 0}
    vertices, tree = _mesh_tree(str(path), path.stat().st_mtime)
    points = [samples.loc[samples[f"f{h}"] >= config.MODEL_FIT_CONTACT_N, [f"x{h}", f"y{h}", f"z{h}"]].to_numpy(float)
              for h in (1, 2)]
    p = np.concatenate(points)
    p = p[np.isfinite(p).all(axis=1)]
    if len(p) < config.MODEL_FIT_MIN_POINTS:
        return {"offset": [0.0, 0.0, 0.0], "residual": None, "points": int(len(p))}
    shift = np.zeros(3)              # applied to the finger points; the model moves the other way
    for _ in range(30):
        d, i = tree.query(p + shift)
        keep = d < np.percentile(d, 80)
        shift = shift + (vertices[i[keep]] - (p[keep] + shift)).mean(axis=0)
    after, _ = tree.query(p + shift)
    return {"offset": (-shift).round(2).tolist(), "residual": round(float(np.median(after)), 1), "points": int(len(p))}
