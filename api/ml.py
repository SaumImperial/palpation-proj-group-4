"""Module C (continued): machine learning on the palpation paths, ported from Carla's prototype.

Two unsupervised analyses over every examination, both from published methods:

1. Motion motifs (Ding 2023; Liang et al. 2021; Li et al. 2019). Each examination's contact path is
   cut into overlapping windows of ML_WINDOW_S seconds; each window is drawn as three small views
   centred on itself, the images are embedded with PCA (eigen-images, Turk & Pentland 1991) and
   grouped with k-means, k chosen by the silhouette (Rousseeuw 1987). Each examination then has a
   motif timeline and a motif mix (share of its windows in each group).
   Carla's version can also embed with a convolutional autoencoder (PyTorch); that is left out here
   because PyTorch is far too large for the deployed backend. PCA was already her fallback.

2. Similarity between examinations, four ways:
   - motif:    Hellinger distance between motif mixes,
   - shape:    distance between PCA embeddings of the whole path in three views (where it went),
   - path:     dynamic time warping (Sakoe & Chiba 1978; Berndt & Clifford 1994) between the
               smoothed top-view paths,
   - sequence: normalised edit distance between region strings (Cristino et al. 2010).
   Each is summarised by average-linkage clustering (Sokal & Michener 1958; k by silhouette), a 2-D
   map by classical multidimensional scaling (Torgerson 1952), and the three nearest examinations.

Plain numpy and scipy, nothing extra to install. Nothing here reads files: the store passes in the
processed examinations.
"""

from __future__ import annotations

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import cdist, squareform

from . import config
from .analysis import patterns as P
from .analysis.styles import _kmeans

REFERENCES = {
    "ding2023": P.REFERENCES["ding2023"],
    "liang2021": "Liang M. et al. (2021) An unsupervised learning method with convolutional auto-encoder for vessel trajectory similarity computation. Ocean Engineering 225:108803. doi:10.1016/j.oceaneng.2021.108803",
    "li2019": "Li L. et al. (2019) Indoor tracking trajectory data similarity analysis with a deep convolutional autoencoder. Sustainable Cities and Society 45:588-595. doi:10.1016/j.scs.2018.12.019",
    "turk1991": "Turk M., Pentland A. (1991) Eigenfaces for recognition. J Cogn Neurosci 3(1):71-86. doi:10.1162/jocn.1991.3.1.71",
    "rousseeuw1987": "Rousseeuw P.J. (1987) Silhouettes: a graphical aid to the interpretation and validation of cluster analysis. J Comput Appl Math 20:53-65. doi:10.1016/0377-0427(87)90125-7",
    "sakoe1978": "Sakoe H., Chiba S. (1978) Dynamic programming algorithm optimization for spoken word recognition. IEEE Trans Acoust Speech Signal Process 26(1):43-49. doi:10.1109/TASSP.1978.1163055",
    "berndt1994": "Berndt D.J., Clifford J. (1994) Using dynamic time warping to find patterns in time series. AAAI Workshop on Knowledge Discovery in Databases, 359-370.",
    "cristino2010": P.REFERENCES["cristino2010"],
    "torgerson1952": "Torgerson W.S. (1952) Multidimensional scaling: I. Theory and method. Psychometrika 17:401-419. doi:10.1007/BF02288916",
    "sokal1958": "Sokal R.R., Michener C.D. (1958) A statistical method for evaluating systematic relationships. Univ Kansas Sci Bull 38:1409-1438.",
}
VIEWS = ("top", "front", "side")
METHOD_NAMES = {"motif": "Motion motifs", "shape": "Overall shape", "path": "Path (DTW)", "sequence": "Region sequence"}


# ---------------------------------------------------------------------------
# windows and their images
# ---------------------------------------------------------------------------

def windows(t: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) positions into an active track with times `t`: windows of ML_WINDOW_S seconds that
    start every ML_WINDOW_STRIDE of a window, kept when at least ML_WINDOW_MIN_ACTIVE of the window is contact."""
    out: list[tuple[int, int]] = []
    need = config.ML_WINDOW_MIN_ACTIVE * config.ML_WINDOW_S * config.SAMPLE_RATE_HZ
    a = 0
    while a < len(t):
        b = int(np.searchsorted(t, t[a] + config.ML_WINDOW_S))
        if b - a >= need:
            out.append((a, b))
        a = max(int(np.searchsorted(t, t[a] + config.ML_WINDOW_S * config.ML_WINDOW_STRIDE)), a + 1)
        if b >= len(t):
            break
    return out


def _stroke(u: np.ndarray, v: np.ndarray, size: int) -> np.ndarray:
    img = np.zeros((size, size))
    if len(u) > 1:
        steps = np.maximum(1, np.ceil(np.hypot(np.diff(u), np.diff(v))).astype(int))
        frac = [np.linspace(0, 1, m, endpoint=False) for m in steps]
        u = np.concatenate([u[k] + (u[k + 1] - u[k]) * f for k, f in enumerate(frac)])
        v = np.concatenate([v[k] + (v[k + 1] - v[k]) * f for k, f in enumerate(frac)])
    img[np.clip(np.round(v).astype(int), 0, size - 1), np.clip(np.round(u).astype(int), 0, size - 1)] = 1.0
    return img


def window_image(points: np.ndarray, size: int = config.ML_MOTIF_SIZE) -> np.ndarray:
    """[3, size, size] stroke images of one window (top, front, side), centred on the window itself
    with ML_MOTIF_EXTENT_MM either side, so every window is drawn at the same scale (as Ding 2023)."""
    if len(points) == 0:
        return np.zeros((3, size, size))
    rel = points - points.mean(axis=0)
    scale, mid = (size - 1) / (2 * config.ML_MOTIF_EXTENT_MM), (size - 1) / 2
    x, y, z = rel[:, 0] * scale, rel[:, 1] * scale, rel[:, 2] * scale
    return np.stack([_stroke(z + mid, x + mid, size), _stroke(z + mid, mid - y, size), _stroke(x + mid, mid - y, size)])


# ---------------------------------------------------------------------------
# embedding, clustering, maps and distances
# ---------------------------------------------------------------------------

def pca(images: np.ndarray, n_components: int) -> tuple[np.ndarray, dict]:
    """Eigen-image embedding: PCA of the flattened images (Turk & Pentland 1991)."""
    X = images.reshape(len(images), -1).astype(float)
    k = int(max(1, min(n_components, len(X) - 1, X.shape[1])))
    if len(X) < 2:
        return np.zeros((len(X), 1)), {"method": "pca", "components": 0, "explainedVariance": 0.0}
    X = X - X.mean(axis=0)
    u, s, _ = np.linalg.svd(X, full_matrices=False)
    var = s ** 2
    return u[:, :k] * s[:k], {"method": "pca", "components": k,
                              "explainedVariance": round(float(var[:k].sum() / max(var.sum(), 1e-12)), 4)}


def silhouette(D: np.ndarray, labels: np.ndarray) -> float:
    """Mean silhouette (Rousseeuw 1987) of a clustering, from the distance matrix."""
    s = []
    for i in range(len(D)):
        same = labels == labels[i]
        same[i] = False
        if not same.any():
            s.append(0.0)
            continue
        a = D[i, same].mean()
        b = min(D[i, labels == c].mean() for c in set(labels.tolist()) if c != labels[i])
        s.append((b - a) / max(a, b) if max(a, b) > 0 else 0.0)
    return float(np.mean(s))


def _best_k(D: np.ndarray, k_range: tuple[int, int], cluster) -> tuple[np.ndarray, dict]:
    best, scores = None, {}
    for k in range(k_range[0], k_range[1] + 1):
        if not 2 <= k < len(D):
            continue
        labels = np.asarray(cluster(k))
        if len(set(labels.tolist())) < 2:
            continue
        score = silhouette(D, labels)
        scores[str(k)] = round(score, 4)
        if best is None or score > best[0]:
            best = (score, k, labels)
    if best is None:
        return np.zeros(len(D), int), {"k": 1, "silhouette": None, "silhouetteByK": {}}
    return _renumber(best[2]), {"k": best[1], "silhouette": round(best[0], 4), "silhouetteByK": scores}


def _renumber(labels: np.ndarray) -> np.ndarray:
    """Groups numbered 0, 1, 2... by size, largest first, so the numbers are stable between runs."""
    order = [c for c, _ in sorted(((c, (labels == c).sum()) for c in set(labels.tolist())), key=lambda x: (-x[1], x[0]))]
    return np.array([order.index(c) for c in labels])


def kmeans_by_silhouette(Z: np.ndarray, k_range: tuple[int, int]) -> tuple[np.ndarray, dict]:
    D = cdist(Z, Z)
    return _best_k(D, k_range, lambda k: _kmeans(Z, k, tries=10, seed=config.ML_SEED))


def average_linkage(D: np.ndarray, k_range: tuple[int, int]) -> tuple[np.ndarray, dict]:
    """Average-linkage agglomerative clustering of a distance matrix (Sokal & Michener 1958), k by silhouette."""
    if len(D) < 3:
        return np.zeros(len(D), int), {"k": 1, "silhouette": None, "silhouetteByK": {}}
    tree = linkage(squareform(D, checks=False), method="average")
    return _best_k(D, k_range, lambda k: fcluster(tree, k, criterion="maxclust") - 1)


def mds_2d(D: np.ndarray) -> np.ndarray:
    """Classical (Torgerson 1952) multidimensional scaling to two coordinates."""
    n = len(D)
    if n < 3:
        return np.zeros((n, 2))
    J = np.eye(n) - 1.0 / n
    w, v = np.linalg.eigh(-0.5 * J @ (D ** 2) @ J)
    order = np.argsort(w)[::-1][:2]
    return v[:, order] * np.sqrt(np.clip(w[order], 0, None))


def dtw(a: np.ndarray, b: np.ndarray) -> float:
    """Dynamic time warping distance between two [n, 2] paths, in mm per step."""
    if len(a) == 0 or len(b) == 0:
        return 0.0
    cost = np.linalg.norm(a[:, None] - b[None], axis=2)
    D = np.full((len(a) + 1, len(b) + 1), np.inf)
    D[0, 0] = 0.0
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            D[i, j] = cost[i - 1, j - 1] + min(D[i - 1, j], D[i, j - 1], D[i - 1, j - 1])
    return float(D[-1, -1] / (len(a) + len(b)))


def resample(points: np.ndarray, n: int = config.ML_DTW_POINTS) -> np.ndarray:
    """n points evenly spaced in time along a path."""
    if len(points) == 0:
        return np.zeros((0, 2))
    if len(points) == 1:
        return np.repeat(points, n, axis=0)
    src, dst = np.linspace(0, 1, len(points)), np.linspace(0, 1, n)
    return np.stack([np.interp(dst, src, points[:, k]) for k in range(points.shape[1])], axis=1)


def hellinger(p: np.ndarray, q: np.ndarray) -> float:
    return float(np.sqrt(0.5 * ((np.sqrt(p) - np.sqrt(q)) ** 2).sum()))


def _summary(D: np.ndarray, ids: list[str], description: str) -> dict:
    labels, info = average_linkage(D, config.ML_EXAM_K_RANGE)
    xy = mds_2d(D)
    nearest = {sid: [{"id": ids[j], "distance": round(float(D[i, j]), 4)}
                     for j in np.argsort(D[i]) if j != i][:3] for i, sid in enumerate(ids)}
    return {"description": description, "distances": np.round(D, 4).tolist(),
            "clusters": {sid: int(c) for sid, c in zip(ids, labels)}, "clustering": info,
            "map": {sid: [round(float(xy[i, 0]), 3), round(float(xy[i, 1]), 3)] for i, sid in enumerate(ids)},
            "nearest": nearest}


# ---------------------------------------------------------------------------
# over every examination
# ---------------------------------------------------------------------------

def analyse(exams: list[dict], geometry) -> dict:
    """Motion motifs and the four similarities. Each item of `exams` has "id", "proc" (processing.Processed)
    and "regionString" (from patterns.analyse)."""
    ids = [e["id"] for e in exams]
    n = len(ids)
    notes: list[str] = []
    paths, whole, win_imgs, win_meta = [], [], [], []
    for k, e in enumerate(exams):
        samples = e["proc"].samples
        active, _ = P.active_mask(samples, geometry)
        idx, _, pos, _ = P.leading_track(samples, active)
        t = samples["t"].to_numpy(float)[idx]
        dt = samples["dt"].to_numpy(float)[idx]
        paths.append(pos[:, [0, 2]])
        whole.append(np.stack([P.rasterise(pos, dt, v, config.ML_MOTIF_SIZE) for v in VIEWS]))
        for a, b in windows(t):
            win_imgs.append(window_image(pos[a:b]))
            win_meta.append((k, float(t[a]), float(t[b - 1] + dt[b - 1])))

    # 1. motion motifs over every window of every examination
    motifs: dict = {"nWindows": len(win_imgs), "windowSeconds": config.ML_WINDOW_S, "k": 1,
                    "embedding": {"method": "none"}, "clustering": {"k": 1}, "sizes": [], "examples": [],
                    "timelines": {}, "mix": {}}
    mix = np.zeros((n, 1))
    if len(win_imgs) >= 4:
        W = np.stack(win_imgs)
        Z, embedding = pca(W, config.ML_LATENT)
        labels, clustering = kmeans_by_silhouette(Z, config.ML_MOTIF_K_RANGE)
        k = int(labels.max()) + 1
        counts = np.zeros((n, k))
        for (e, _, _), lab in zip(win_meta, labels):
            counts[e, lab] += 1
        mix = counts / np.clip(counts.sum(axis=1, keepdims=True), 1, None)
        examples = []
        for c in range(k):                                   # the window nearest each group's middle
            members = np.flatnonzero(labels == c)
            j = members[np.argmin(np.linalg.norm(Z[members] - Z[members].mean(axis=0), axis=1))]
            e, a, b = win_meta[j]
            examples.append({"id": ids[e], "tStart": round(a, 2), "tEnd": round(b, 2),
                             "views": {v: P.png_b64(W[j][i]) for i, v in enumerate(VIEWS)}})
        motifs.update({"k": k, "embedding": embedding, "clustering": clustering,
                       "sizes": counts.sum(axis=0).astype(int).tolist(), "examples": examples,
                       "timelines": {sid: [{"tStart": round(a, 2), "tEnd": round(b, 2), "motif": int(lab)}
                                           for (e, a, b), lab in zip(win_meta, labels) if e == i]
                                     for i, sid in enumerate(ids)},
                       "mix": {sid: np.round(mix[i], 4).tolist() for i, sid in enumerate(ids)}})
    else:
        notes.append("Too few windows of contact to find motion motifs.")

    # 2. four ways to measure how alike two examinations are
    methods: dict = {}
    if n >= 2:
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]

        def matrix(dist) -> np.ndarray:
            D = np.zeros((n, n))
            for i, j in pairs:
                D[i, j] = D[j, i] = dist(i, j)
            return D

        methods["motif"] = _summary(matrix(lambda i, j: hellinger(mix[i], mix[j])), ids,
                                    "Hellinger distance between the motif mixes")
        Zs, info = pca(np.stack(whole), min(8, n - 1))
        D = cdist(Zs, Zs)
        methods["shape"] = _summary(D / D.max() if D.max() > 0 else D, ids,
                                    f"distance between PCA embeddings of the whole path in three views "
                                    f"({info['components']} components, {info['explainedVariance']:.0%} of the variance)")
        smooth_n = round(config.SAMPLE_RATE_HZ)
        tracks = [resample(P.smooth(p, smooth_n) if len(p) > 4 * smooth_n else p) for p in paths]
        methods["path"] = _summary(matrix(lambda i, j: dtw(tracks[i], tracks[j])), ids,
                                   f"dynamic time warping between the smoothed top-view paths, "
                                   f"{config.ML_DTW_POINTS} points each, mm per step")
        strings = [e["regionString"] for e in exams]
        methods["sequence"] = _summary(
            matrix(lambda i, j: P.levenshtein(strings[i], strings[j]) / max(len(strings[i]), len(strings[j]), 1)),
            ids, "edit distance between the region-visit strings, divided by the longer one")
    else:
        notes.append("At least two examinations are needed to compare them.")

    return {"ids": ids, "motifs": motifs, "methods": methods, "methodNames": METHOD_NAMES,
            "notes": notes, "references": REFERENCES}
