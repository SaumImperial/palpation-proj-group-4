"""Fit a per-session shift of the breast model to the finger contact points.

Run from the repo root after scripts/ingest_all.py and scripts/make_mesh.py::

    python scripts/fit_session_offsets.py

The model (or the tracker transmitter) was not in exactly the same place in
every recording: refitting each session moves it by up to ~18 mm. For each
ingested session with enough pressing frames this script fits a translation
of the model surface to those frames (translation-only ICP, 80 % inliers)
and writes ``data/model/session_offsets.json``:

    {"ID014": {"model_offset_mm": [dx, dy, dz], "median_residual_mm": 7.2, "n_contact": 1889}, ...}

``GET /sessions/{id}/path`` returns the offset and the viewer shifts the
model by it. Sessions without enough contact keep the shared alignment.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import config  # noqa: E402
from app.data import io as data_io  # noqa: E402
from app.processing import baseline  # noqa: E402

MIN_CONTACT = 100
CONTACT_N = 1.0
OUT = ROOT / "data" / "model" / "session_offsets.json"


def main() -> None:
    mesh_path = config.model_mesh_json()
    if not mesh_path.is_file():
        sys.exit(f"{mesh_path} not found; run scripts/make_mesh.py first")
    V = np.asarray(json.loads(mesh_path.read_text())["vertices"], dtype=float)
    tree = cKDTree(V)
    out: dict[str, dict] = {}
    for entry in data_io.list_sessions(config.metadata_csv(), config.processed_dir()):
        if not entry["ingested"]:
            continue
        s = data_io.load_session(entry["session_id"], config.processed_dir())
        pts = [s.finger_positions[(baseline.finger_force(s, f) >= CONTACT_N) & baseline.valid_position_mask(s, f), f, :] for f in range(2)]
        P = np.concatenate(pts)
        if len(P) < MIN_CONTACT:
            print(f"{s.id}: {len(P)} contact frames, keeping the shared alignment")
            continue
        t = np.zeros(3)  # shift applied to the finger points == -(shift of the model)
        for _ in range(30):
            d, i = tree.query(P + t)
            keep = d < np.percentile(d, 80)
            t = t + (V[i[keep]] - (P[keep] + t)).mean(0)
        d0, _ = tree.query(P)
        d1, _ = tree.query(P + t)
        model_offset = (-t).round(2).tolist()
        out[s.id] = {"model_offset_mm": model_offset, "median_residual_mm": round(float(np.median(d1)), 2), "n_contact": int(len(P))}
        print(f"{s.id}: model offset {model_offset} mm, median residual {np.median(d0):.1f} -> {np.median(d1):.1f} mm ({len(P)} contact frames)")
    OUT.write_text(json.dumps(out, indent=2))
    print(f"wrote {len(out)} offsets to {OUT}")


if __name__ == "__main__":
    main()
