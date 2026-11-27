"""Module C (analysis): Group analysis: where each examination sits among the others, and technique styles found by clustering.

No labels are needed. Plain numpy so nothing extra has to be installed.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config

# measures used to group examinations by technique, with words for high and low values
STYLE_FEATURES = {
    "coverage_total_pct": ("thorough coverage", "patchy coverage"),
    "exam_time_s": ("long examination", "short examination"),
    "mean_force": ("firm pressure", "gentle pressure"),
    "deep_pct": ("lots of deep pressure", "little deep pressure"),
    "coverage_per_min": ("covers ground fast", "covers ground slowly"),
    "revisit_pct": ("goes back over areas", "rarely goes back"),
    "press_hop_mm": ("jumps between spots", "small ordered steps"),
    "path_per_pct_mm": ("lots of travel per area", "little travel per area"),
}
MIN_PRESSES = 10        # fewer than this means the sensors barely recorded anything


def _kmeans(points: np.ndarray, k: int, tries: int = 25, seed: int = 0) -> np.ndarray:
    """Best of several k-means runs. Seeded so the groups do not change between page loads."""
    rng = np.random.default_rng(seed)
    best, best_cost = np.zeros(len(points), int), np.inf
    for _ in range(tries):
        centres = points[rng.choice(len(points), k, replace=False)]
        for _ in range(100):
            labels = np.argmin(((points[:, None] - centres[None]) ** 2).sum(-1), axis=1)
            new = np.array([points[labels == j].mean(0) if (labels == j).any() else centres[j] for j in range(k)])
            if np.allclose(new, centres):
                break
            centres = new
        cost = float(((points - centres[labels]) ** 2).sum())
        if cost < best_cost:
            best, best_cost = labels, cost
    return best


def _describe(z_mean: pd.Series) -> tuple[str, list[str]]:
    """Name a group after the two measures where it differs most from everyone else."""
    top = z_mean.abs().sort_values(ascending=False).index[:3]
    words = [STYLE_FEATURES[k][0 if z_mean[k] > 0 else 1] for k in top]
    return words[0].capitalize() + ", " + words[1], words


def styles(table: pd.DataFrame, k: int = config.STYLE_GROUPS) -> dict:
    """Technique styles: 2D map of every examination (PCA) and k groups (k-means)."""
    usable = table[table["n_presses"] >= MIN_PRESSES].reset_index(drop=True)
    left_out = table.loc[table["n_presses"] < MIN_PRESSES, "exam_id"].tolist()
    feats = [f for f in STYLE_FEATURES if f in usable.columns]
    if len(usable) < k + 1:
        return {"points": [], "groups": [], "leftOut": left_out, "features": feats, "explained": []}

    x = usable[feats].astype(float)
    x = x.fillna(x.median())
    z = (x - x.mean()) / x.std(ddof=0).replace(0, 1)
    u, s, vt = np.linalg.svd(z.to_numpy(), full_matrices=False)
    xy = u[:, :2] * s[:2]
    explained = (s ** 2 / (s ** 2).sum())[:2]
    labels = _kmeans(z.to_numpy(), k)

    # number groups by size so colours stay stable
    order = pd.Series(labels).value_counts().index.tolist()
    labels = np.array([order.index(g) for g in labels])
    groups = []
    for g in range(k):
        members = usable.loc[labels == g, "exam_id"].tolist()
        name, words = _describe(z[labels == g].mean())
        groups.append({"id": g, "name": name, "traits": words, "members": members})
    return {
        "points": [{"id": e, "x": float(a), "y": float(b), "group": int(g)}
                   for e, (a, b), g in zip(usable["exam_id"], xy, labels)],
        "groups": groups, "leftOut": left_out, "features": feats,
        "explained": [float(v) for v in explained],
        "axes": [_axis_words(vt[i], feats) for i in range(2)],
    }


def _axis_words(weights: np.ndarray, feats: list[str]) -> str:
    """What moving right (or up) on the map means, from the two biggest weights."""
    top = np.argsort(-np.abs(weights))[:2]
    return " and ".join(STYLE_FEATURES[feats[i]][0 if weights[i] > 0 else 1] for i in top)


def rank_of(table: pd.DataFrame, exam_id: str, key: str) -> dict:
    """Where one examination sits on one measure: rank 1 = highest value."""
    values = table[key].astype(float)
    mine = float(values[table["exam_id"] == exam_id].iloc[0])
    valid = values.dropna()
    if np.isnan(mine) or valid.empty:
        return {"rank": None, "n": int(len(valid)), "median": float(valid.median()) if len(valid) else None}
    return {"rank": int((valid > mine).sum()) + 1, "n": int(len(valid)), "median": float(valid.median()),
            "min": float(valid.min()), "max": float(valid.max())}


def exam_events(events: list[dict], samples: pd.DataFrame) -> list[dict]:
    """Transcript events moved onto the examination's own clock (which starts at 0)."""
    if not events or samples.empty:
        return []
    shift = float(samples["t_raw"].iloc[0] - samples["t"].iloc[0])
    end = float(samples["t"].iloc[-1])
    out = []
    for e in events:
        t = e["time"] - shift
        if -1.0 <= t <= end + 1.0:
            out.append({**e, "time": min(max(t, 0.0), end)})
    return out
