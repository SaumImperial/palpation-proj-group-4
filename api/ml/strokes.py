"""Stroke types: cut every examination into short pieces of movement, describe each piece's shape,
and group similar pieces with k-means (no labels needed).

Two ways of describing a piece are compared:
- shape measures: length, size, straightness, turning, force, up-and-down vs across (easy to explain)
- grid + POD: where the piece goes on a small grid around itself (first and second half separately),
  reduced to its main patterns with POD/PCA, as in grid-based gesture clustering

The groups are checked for stability: the clustering is repeated on random 80% subsets and compared with
the full result (adjusted Rand index, 1 = identical).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

from .. import config
from ..analysis.pathing import zone_centre, zone_of
from ..data.models import Geometry
from ..processing import Processed

SHAPE = ["length_mm", "size_mm", "straightness", "turns", "force", "up_down"]


def pieces(proc: Processed, geometry: Geometry, rows: int = config.STROKE_ROWS) -> pd.DataFrame:
    """Pieces of `rows` samples of continuous contact on one breast, with shape measures and grid features."""
    s = proc.samples
    on = (s["contact"] & (s["breast"] != "")).to_numpy()
    x = s["ax"].rolling(3, center=True, min_periods=1).mean().to_numpy()
    z = s["az"].rolling(3, center=True, min_periods=1).mean().to_numpy()
    t, f, br = s["t"].to_numpy(), s["force"].to_numpy(), s["breast"].to_numpy()
    idx = np.flatnonzero(on)
    if len(idx) < rows:
        return pd.DataFrame()
    breaks = (np.diff(t[idx]) > config.ROUTE_LIFT_S) | (br[idx][1:] != br[idx][:-1]) \
        | (np.hypot(np.diff(x[idx]), np.diff(z[idx])) > config.MAX_STEP_MM)
    cuts = np.r_[0, np.flatnonzero(breaks) + 1, len(idx)]
    out = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        run = idx[a:b]
        for c in range(0, len(run) - rows + 1, rows):
            p = run[c:c + rows]
            out.append(_describe(x[p], z[p], f[p], t[p], br[p[0]], geometry))
    return pd.DataFrame(out)


def _describe(px, pz, f, t, breast, geometry: Geometry) -> dict:
    outer = 1.0 if geometry.breasts[breast].centre_z > 0 else -1.0
    u, v = px - px.mean(), outer * (pz - pz.mean())               # centred, outer side positive
    step = np.hypot(np.diff(px), np.diff(pz))
    length = float(step.sum())
    heading = np.arctan2(np.diff(pz), np.diff(px))[step > 1.0]
    turns = float(np.abs(np.angle(np.exp(1j * np.diff(heading)))).sum() / (2 * np.pi)) if len(heading) > 2 else 0.0
    du, dv = np.abs(np.diff(u)).sum(), np.abs(np.diff(v)).sum()
    half, size = len(u) // 2, config.STROKE_GRID_MM
    grids = []
    for part in (slice(0, half), slice(half, None)):
        h, _, _ = np.histogram2d(u[part], v[part], bins=config.STROKE_GRID, range=[[-size, size], [-size, size]])
        grids.append(gaussian_filter(h / max(h.sum(), 1), 0.7).ravel())
    return {"breast": breast, "x": float(px.mean()), "z": float(pz.mean()), "t_start": float(t[0]), "t_end": float(t[-1]),
            "length_mm": length, "size_mm": float(np.hypot(np.ptp(u), np.ptp(v))),
            "straightness": float(np.hypot(u[-1] - u[0], v[-1] - v[0]) / length) if length else 0.0,
            "turns": turns, "force": float(f.mean()), "up_down": float(du / (du + dv)) if du + dv else 0.5,
            "grid": np.concatenate(grids), "path_u": np.round(u, 1).tolist(), "path_v": np.round(v, 1).tolist()}


def _shape_matrix(p: pd.DataFrame) -> np.ndarray:
    d = p[SHAPE].astype(float).copy()
    d["length_mm"], d["size_mm"] = np.log1p(d["length_mm"]), np.log1p(d["size_mm"])
    return ((d - d.mean()) / d.std(ddof=0).replace(0, 1)).to_numpy()


def _pod_matrix(p: pd.DataFrame, keep: float = config.STROKE_POD_KEEP) -> tuple[np.ndarray, float]:
    g = np.stack(p["grid"].to_numpy())
    g = g - g.mean(0)
    _, s, vt = np.linalg.svd(g, full_matrices=False)
    share = s ** 2 / (s ** 2).sum()
    n = int(np.searchsorted(np.cumsum(share), keep)) + 1
    return g @ vt[:n].T, n


def _stability(features: np.ndarray, labels: np.ndarray, k: int, repeats: int = config.STROKE_REPEATS) -> float:
    scores = []
    for r in range(repeats):
        keep = np.random.default_rng(r).random(len(features)) < 0.8
        km = KMeans(k, n_init=10, random_state=r).fit(features[keep])
        scores.append(adjusted_rand_score(labels, km.predict(features)))
    return float(np.mean(scores))


def choose_k(features: np.ndarray) -> dict:
    """Try 3 to 6 groups. Keep the stable ones (same groups on random 80% subsets), then the best separated."""
    tried = []
    for k in range(config.STROKE_K_MIN, config.STROKE_K_MAX + 1):
        labels = KMeans(k, n_init=20, random_state=0).fit_predict(features)
        tried.append({"k": k, "labels": labels, "silhouette": float(silhouette_score(features, labels)),
                      "stability": _stability(features, labels, k)})
    stable = [c for c in tried if c["stability"] >= config.STROKE_MIN_STABILITY]
    best = max(stable, key=lambda c: c["silhouette"]) if stable else max(tried, key=lambda c: c["stability"])
    return {**best, "tried": [{key: c[key] for key in ("k", "silhouette", "stability")} for c in tried]}


def _name(group: pd.Series, every: pd.DataFrame) -> str:
    """Plain name from how this group compares with all pieces."""
    med = every[SHAPE].median()
    if group["length_mm"] < 0.5 * med["length_mm"]:
        return "Pressing in one spot"
    way = "up and down" if group["up_down"] >= 0.55 else "across" if group["up_down"] <= 0.45 else ""
    if group["force"] > 1.5 * med["force"]:
        return "Firm circling" if group["turns"] >= med["turns"] else "Firm sweeps"
    if group["straightness"] >= 1.4 * med["straightness"]:
        return "Straight sweeps" + (f", {way}" if way else "")
    return "Circling" + (f", moving {way}" if way else "")


def stroke_types(procs: dict[str, Processed], geometry: Geometry) -> dict:
    """Stroke types across every examination: what they look like, each examiner's mix, and where they are used."""
    parts = [pieces(p, geometry).assign(exam_id=eid) for eid, p in procs.items()]
    p = pd.concat([x for x in parts if len(x)], ignore_index=True) if any(len(x) for x in parts) else pd.DataFrame()
    if len(p) < config.STROKE_MIN_PIECES:
        return {"pieces": int(len(p)), "types": [], "mix": {}, "zones": [], "methods": []}

    shape = _shape_matrix(p)
    pod, n_modes = _pod_matrix(p)
    both = np.c_[shape, pod / pod.std()]
    methods = []
    for name, feats in (("Shape measures", shape), ("Grid + POD", pod), ("Both together", both)):
        c = choose_k(feats)
        methods.append({"method": name, "k": c["k"], "silhouette": c["silhouette"], "stability": c["stability"],
                        "tried": c["tried"], "labels": c["labels"], "features": feats})
    main = methods[0]                                             # the explainable one is shown; the others are compared
    p["type"] = main["labels"]

    types = []
    centres = np.stack([main["features"][p["type"] == g].mean(0) for g in range(main["k"])])
    for g in range(main["k"]):
        mine = p[p["type"] == g]
        typical = mine[SHAPE].median()
        near = np.argsort(np.linalg.norm(main["features"][p["type"] == g] - centres[g], axis=1))[:config.STROKE_EXAMPLES]
        types.append({"id": g, "name": _name(typical, p), "pieces": int(len(mine)), "share_pct": 100 * len(mine) / len(p),
                      **{k: float(typical[k]) for k in SHAPE},
                      "examples": [{"u": mine.iloc[i]["path_u"], "v": mine.iloc[i]["path_v"]} for i in near]})
    _unique_names(types)

    mix = (pd.crosstab(p["exam_id"], p["type"], normalize="index") * 100).round(1)
    zone = zone_of(p["x"].to_numpy(), p["z"].to_numpy(), geometry)
    p["zone"] = zone
    zones = []
    for zname, here in p[p["zone"] != ""].groupby("zone"):
        per_exam = pd.crosstab(here["exam_id"], here["type"], normalize="index")
        share = per_exam.mean().reindex(range(main["k"]), fill_value=0.0)
        cx, cz = zone_centre(zname, geometry)
        zones.append({"zone": zname, "x": cx, "z": cz, "examiners": int(len(per_exam)), "pieces": int(len(here)),
                      "top_type": int(share.idxmax()), "agreement_pct": float(100 * share.max())})
    return {
        "pieces": int(len(p)), "seconds_per_piece": config.STROKE_ROWS / config.SAMPLE_RATE_HZ, "pod_modes": n_modes,
        "types": types,
        "mix": {e: {int(k): float(v) for k, v in row.items()} for e, row in mix.iterrows()},
        "zones": zones,
        "methods": [{k: m[k] for k in ("method", "k", "silhouette", "stability", "tried")} for m in methods],
        "timeline": {e: [{"start": float(r.t_start), "end": float(r.t_end), "type": int(r.type)}
                         for r in rows.itertuples()] for e, rows in p.groupby("exam_id")},
    }


def _unique_names(types: list[dict]) -> None:
    """Two groups with the same name are told apart by size."""
    by_name: dict[str, list[dict]] = {}
    for t in types:
        by_name.setdefault(t["name"], []).append(t)
    for same in by_name.values():
        if len(same) > 1:
            for t in sorted(same, key=lambda t: t["size_mm"]):
                t["name"] += f" ({t['size_mm']:.0f} mm wide)"


if __name__ == "__main__":
    from .. import processing
    from ..data import io
    dataset = io.load_dataset(config.DATA_DIR, config.DEFAULT_VERSION)
    procs = {e.exam_id: processing.process(e, dataset.geometry) for e in dataset.exams}
    r = stroke_types(procs, dataset.geometry)
    print(f"{r['pieces']} pieces of {r['seconds_per_piece']:.1f} s.")
    for m in r["methods"]:
        print(f"  {m['method']:15s} {m['k']} groups, separation {m['silhouette']:.2f}, stability {m['stability']:.2f}")
    for t in r["types"]:
        print(f"  {t['name']:35s} {t['share_pct']:4.0f}%  {t['length_mm']:5.0f} mm  {t['turns']:.1f} turns  {t['force']:.2f} N")
    print(pd.DataFrame(r["mix"]).T.round(0).to_string())
