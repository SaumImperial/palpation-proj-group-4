"""Convert the lab's breast model OBJ into the tracker frame and decimate it.

Run from the repo root::

    python scripts/make_mesh.py "../Data/3D Breast Model/full_breast model.obj"

Writes ``data/model/breast_mesh.json`` (gitignored: lab asset) that
``GET /model/mesh`` serves. The mesh was captured with the same tracking
system as the palpation data, so the two frames differ by an axis swap and an
offset only. The transform below was fitted (18 Nov 2026) by matching the
frames where a finger presses the model to the mesh surface across nine
recordings: median residual 5.9 mm, 90th percentile 17.5 mm, and a free
rigid fit changes the rotation by only 0.2 degrees. It is an estimate until
the lab confirms it.

    tracker_x = -(mesh_y - 1649.2)
    tracker_y = -(mesh_z + 58.2)
    tracker_z =   mesh_x + 5.0
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "model" / "breast_mesh.json"

# mesh = R @ tracker + T  (fitted); we need the inverse to serve tracker-frame coordinates
R_MESH_FROM_TRACKER = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], dtype=float)
T_MESH_FROM_TRACKER = np.array([-5.0, 1649.2, -58.2])
ALIGNMENT = {
    "method": "axis permutation + translation fitted to finger contact points (ICP, 9 recordings)",
    "median_residual_mm": 5.9,
    "p90_residual_mm": 17.5,
    "estimated": True,
}


def read_obj(path: Path) -> tuple[np.ndarray, np.ndarray]:
    verts: list[list[float]] = []
    faces: list[list[int]] = []
    with path.open() as fh:
        for line in fh:
            if line.startswith("v "):
                verts.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                idx = [int(tok.split("/")[0]) - 1 for tok in line.split()[1:]]
                for k in range(1, len(idx) - 1):  # fan-triangulate polygons
                    faces.append([idx[0], idx[k], idx[k + 1]])
    return np.asarray(verts, dtype=np.float64), np.asarray(faces, dtype=np.int64)


def to_tracker_frame(mesh_xyz: np.ndarray) -> np.ndarray:
    return (mesh_xyz - T_MESH_FROM_TRACKER) @ R_MESH_FROM_TRACKER  # R is orthogonal: inverse = transpose


def decimate(verts: np.ndarray, faces: np.ndarray, cell_mm: float) -> tuple[np.ndarray, np.ndarray]:
    """Vertex clustering: merge vertices that fall in the same cubic cell."""
    cells = np.floor((verts - verts.min(0)) / cell_mm).astype(np.int64)
    _, inverse = np.unique(cells, axis=0, return_inverse=True)
    inverse = inverse.ravel()
    n_new = inverse.max() + 1
    sums = np.zeros((n_new, 3))
    counts = np.zeros(n_new)
    np.add.at(sums, inverse, verts)
    np.add.at(counts, inverse, 1)
    new_verts = sums / counts[:, None]
    f = inverse[faces]
    ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    f = np.unique(np.sort(f[ok], axis=1), axis=0)
    used = np.unique(f)
    remap = -np.ones(n_new, dtype=np.int64)
    remap[used] = np.arange(used.size)
    return new_verts[used], remap[f]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("obj", type=Path)
    ap.add_argument("--cell-mm", type=float, default=6.0, help="decimation cell size (default 6 mm)")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    if not args.obj.is_file():
        sys.exit(f"{args.obj} not found")
    verts, faces = read_obj(args.obj)
    verts = to_tracker_frame(verts)
    dv, df = decimate(verts, faces, args.cell_mm)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "frame": "trakSTAR_mm",
        "source": args.obj.name,
        "alignment": ALIGNMENT,
        "n_vertices": int(len(dv)),
        "n_faces": int(len(df)),
        "vertices": np.round(dv, 1).tolist(),
        "faces": df.tolist(),
    }
    args.out.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"{len(verts)} -> {len(dv)} vertices, {len(faces)} -> {len(df)} faces, {args.out.stat().st_size / 1e6:.2f} MB -> {args.out}")
    lo, hi = dv.min(0).round(0), dv.max(0).round(0)
    print(f"tracker-frame bbox x[{lo[0]:.0f},{hi[0]:.0f}] y[{lo[1]:.0f},{hi[1]:.0f}] z[{lo[2]:.0f},{hi[2]:.0f}]")


if __name__ == "__main__":
    main()
