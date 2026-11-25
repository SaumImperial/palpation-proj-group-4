"""Convert the lab's breast model OBJ into the tracker frame and decimate it.

Run from the repo root::

    python scripts/make_mesh.py "path/to/full_breast_model.obj"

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
import os
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("PALPATION_DATA_DIR", ROOT / "data")) / "model" / "breast_mesh.json"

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
    """Vertices and triangles, with each triangle wound to match the exported normals.

    Plotly shades a mesh from its face orientation, so a consistent outward
    winding matters more than exact normals.
    """
    verts: list[list[float]] = []
    normals: list[list[float]] = []
    faces: list[list[int]] = []
    face_normals: list[list[int]] = []
    with path.open() as fh:
        for line in fh:
            if line.startswith("v "):
                verts.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("vn "):
                normals.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("f "):
                toks = [tok.split("/") for tok in line.split()[1:]]
                idx = [int(tk[0]) - 1 for tk in toks]
                nidx = [int(tk[2]) - 1 if len(tk) > 2 and tk[2] else -1 for tk in toks]
                for k in range(1, len(idx) - 1):  # fan-triangulate polygons
                    faces.append([idx[0], idx[k], idx[k + 1]])
                    face_normals.append([nidx[0], nidx[k], nidx[k + 1]])
    V = np.asarray(verts, dtype=np.float64)
    F = np.asarray(faces, dtype=np.int64)
    if normals and all(n >= 0 for n in np.asarray(face_normals).ravel()):
        N = np.asarray(normals, dtype=np.float64)
        ref = N[np.asarray(face_normals)].mean(axis=1)
        geom = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        flip = (geom * ref).sum(axis=1) < 0
        F[flip] = F[flip][:, [0, 2, 1]]
    return V, F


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
    f = f[ok]
    _, first = np.unique(np.sort(f, axis=1), axis=0, return_index=True)  # dedupe, keep winding
    f = f[np.sort(first)]
    used = np.unique(f)
    remap = -np.ones(n_new, dtype=np.int64)
    remap[used] = np.arange(used.size)
    return new_verts[used], remap[f]


def smooth(verts: np.ndarray, faces: np.ndarray, iterations: int = 3, lam: float = 0.5) -> np.ndarray:
    """Laplacian smoothing: move each vertex towards the mean of its neighbours."""
    n = len(verts)
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges = np.concatenate([edges, edges[:, ::-1]])
    deg = np.bincount(edges[:, 0], minlength=n).astype(float)
    deg[deg == 0] = 1
    out = verts.copy()
    for _ in range(iterations):
        acc = np.zeros_like(out)
        np.add.at(acc, edges[:, 0], out[edges[:, 1]])
        out = out + lam * (acc / deg[:, None] - out)
    return out


BREAST_RISE_MM = 12.0  # a top-surface vertex this far above its local baseline belongs to a mound
BASELINE_RADIUS_MM = 80.0


def breast_region(verts: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Flag the top surface and, within it, the two breast mounds.

    Tracker frame: y is up. A vertex is on the top surface when its normal
    points up; it is "breast" when it rises more than ``BREAST_RISE_MM`` above
    the mean height of the top surface within ``BASELINE_RADIUS_MM`` around it
    (in the top view). This is geometry only, no clinical landmark: replace it
    with nipple-centred regions once the lab provides them.
    """
    fn = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    vn = np.zeros_like(verts)
    for k in range(3):
        np.add.at(vn, faces[:, k], fn)
    vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
    top = vn[:, 1] > 0.3
    xz = verts[:, [0, 2]]
    tree = cKDTree(xz[top])
    heights = verts[top, 1]
    rise = np.zeros(len(verts))
    for i in np.where(top)[0]:
        nb = tree.query_ball_point(xz[i], BASELINE_RADIUS_MM)
        rise[i] = verts[i, 1] - heights[nb].mean()
    breast = top & (rise > BREAST_RISE_MM)
    return top, breast


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("obj", type=Path)
    ap.add_argument("--cell-mm", type=float, default=6.0, help="decimation cell size (default 6 mm)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--smooth", type=int, default=8, help="Laplacian smoothing iterations (default 8)")
    args = ap.parse_args()
    if not args.obj.is_file():
        sys.exit(f"{args.obj} not found")
    verts, faces = read_obj(args.obj)
    verts = to_tracker_frame(verts)
    dv, df = decimate(verts, faces, args.cell_mm)
    if args.smooth:
        dv = smooth(dv, df, args.smooth)
    top, breast = breast_region(dv, df)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "frame": "trakSTAR_mm",
        "source": args.obj.name,
        "alignment": ALIGNMENT,
        "n_vertices": int(len(dv)),
        "n_faces": int(len(df)),
        "vertices": np.round(dv, 1).tolist(),
        "faces": df.tolist(),
        "top_surface": top.astype(int).tolist(),
        "breast_region": breast.astype(int).tolist(),
    }
    args.out.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"{len(verts)} -> {len(dv)} vertices, {len(faces)} -> {len(df)} faces, {args.out.stat().st_size / 1e6:.2f} MB -> {args.out}")
    lo, hi = dv.min(0).round(0), dv.max(0).round(0)
    print(f"top surface: {top.sum()} vertices, breast region: {breast.sum()} vertices ({breast.sum() / max(top.sum(), 1) * 100:.0f}% of the top surface)")
    print(f"tracker-frame bbox x[{lo[0]:.0f},{hi[0]:.0f}] y[{lo[1]:.0f},{hi[1]:.0f}] z[{lo[2]:.0f},{hi[2]:.0f}]")


if __name__ == "__main__":
    main()
