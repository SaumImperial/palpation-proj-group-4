"""Module C: machine learning on palpation paths.

Two unsupervised analyses, both reproducing published methods on module B
outputs (cleaned positions, forces, timestamps) and the images drawn by
:mod:`api.patterns`:

1. **Motion motifs** (Ding 2023; Liang et al. 2021; Li et al. 2019). Every
   active track is cut into overlapping windows of ``WINDOW_S`` seconds that
   advance by three quarters of their length, each window is drawn as three
   orthographic 32 x 32 views centred on its own centroid, a convolutional
   autoencoder (PyTorch, when installed) or PCA (eigen-images, Turk &
   Pentland 1991) embeds the images, and k-means groups them with ``k``
   chosen by the silhouette index (Rousseeuw 1987). Each session then has a
   motif timeline and a motif histogram (share of its windows per cluster).

2. **Session similarity** with four distances, each a standard method:

   * ``motif``: Hellinger distance between the motif histograms,
   * ``shape``: Euclidean distance between PCA embeddings of the whole-session
     three-view images at a fixed scale (where the examination went),
   * ``path``: dynamic time warping (Sakoe & Chiba 1978; Berndt & Clifford
     1994) between the smoothed top-view tracks resampled to ``DTW_POINTS``,
   * ``sequence``: normalised Levenshtein distance between region strings,
     the string-edit comparison of scanpaths (Cristino et al. 2010).

   Each distance matrix is summarised by average-linkage agglomerative
   clustering (Sokal & Michener 1958; silhouette-chosen ``k``) and a 2-D
   classical multidimensional scaling map (Torgerson 1952) for plotting.

Nothing here reads files; :mod:`api.routes` assembles the inputs and
:mod:`api.store` caches the result until the data change.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np

from . import patterns as P

WINDOW_S = 5.0  # Ding (2023) used 4.2-5.4 s windows on 10 Hz data
WINDOW_STRIDE = 0.75  # start advances by three quarters of the window (Lu 2022; Ding 2023)
WINDOW_MIN_ACTIVE = 0.5  # a window needs this share of active frames
MOTIF_SIZE = 32  # window images are small motion shapes
MOTIF_EXTENT_MM = 60.0  # half-width of the box a window is drawn in, centred on its centroid
MOTIF_K_RANGE = (3, 8)
SESSION_K_RANGE = (2, 5)
DTW_POINTS = 100
CAE_EPOCHS = int(os.environ.get("PALPATION_CAE_EPOCHS", "80"))
CAE_LATENT = 16
SEED = 0

REFERENCES = {
    "ding2023": P.REFERENCES["ding2023"],
    "liang2021": "Liang M. et al. (2021) An unsupervised learning method with convolutional auto-encoder for vessel trajectory similarity computation. Ocean Engineering 225:108803. doi:10.1016/j.oceaneng.2021.108803",
    "li2019": "Li L. et al. (2019) Indoor tracking trajectory data similarity analysis with a deep convolutional autoencoder. Sustainable Cities and Society 45:588-595. doi:10.1016/j.scs.2018.12.019",
    "masci2011": "Masci J. et al. (2011) Stacked convolutional auto-encoders for hierarchical feature extraction. ICANN 2011, LNCS 6791:52-59. doi:10.1007/978-3-642-21735-7_7",
    "turk1991": "Turk M., Pentland A. (1991) Eigenfaces for recognition. J Cogn Neurosci 3(1):71-86. doi:10.1162/jocn.1991.3.1.71",
    "rousseeuw1987": "Rousseeuw P.J. (1987) Silhouettes: a graphical aid to the interpretation and validation of cluster analysis. J Comput Appl Math 20:53-65. doi:10.1016/0377-0427(87)90125-7",
    "sakoe1978": "Sakoe H., Chiba S. (1978) Dynamic programming algorithm optimization for spoken word recognition. IEEE Trans Acoust Speech Signal Process 26(1):43-49. doi:10.1109/TASSP.1978.1163055",
    "berndt1994": "Berndt D.J., Clifford J. (1994) Using dynamic time warping to find patterns in time series. AAAI Workshop on Knowledge Discovery in Databases, 359-370.",
    "cristino2010": P.REFERENCES["cristino2010"],
    "torgerson1952": "Torgerson W.S. (1952) Multidimensional scaling: I. Theory and method. Psychometrika 17:401-419. doi:10.1007/BF02288916",
    "sokal1958": "Sokal R.R., Michener C.D. (1958) A statistical method for evaluating systematic relationships. Univ Kansas Sci Bull 38:1409-1438.",
}


# ---------------------------------------------------------------------------
# windows and their images
# ---------------------------------------------------------------------------


def windows(idx: np.ndarray, t: np.ndarray, rate_hz: float) -> list[tuple[int, int]]:
    """Index ranges ``(a, b)`` into the active track ``idx`` for Ding-style sliding windows.

    A window spans ``WINDOW_S`` seconds of recording from active frame ``a``
    and keeps only the active frames inside it; it is dropped when fewer than
    ``WINDOW_MIN_ACTIVE`` of the recording frames in that span are active.
    """
    out: list[tuple[int, int]] = []
    if idx.size == 0:
        return out
    n_span = max(2, int(round(WINDOW_S * rate_hz)))
    a = 0
    while a < idx.size:
        t_end = t[idx[a]] + WINDOW_S
        b = int(np.searchsorted(t[idx], t_end, side="left"))
        if b - a >= WINDOW_MIN_ACTIVE * n_span:
            out.append((a, b))
        # advance by 3/4 of the window in recording time
        t_next = t[idx[a]] + WINDOW_S * WINDOW_STRIDE
        nxt = int(np.searchsorted(t[idx], t_next, side="left"))
        a = max(nxt, a + 1)
        if b >= idx.size and nxt >= idx.size:
            break
    return out


_MOTIF_VIEWS = {
    "top": (0, 2),  # (x, z) -> drawn as (z across, x down)
    "front": (2, 1),  # (z, y)
    "side": (0, 1),  # (x, y)
}


def window_image(points: np.ndarray, size: int = MOTIF_SIZE, extent: float = MOTIF_EXTENT_MM) -> np.ndarray:
    """``[3, size, size]`` binary views of one window, centred on its centroid, in [0, 1].

    Top view: z across, x down (head at the top). Front view: z across, y up.
    Side view: x across, y up. ``extent`` mm either side of the centroid fills
    the image, so every window is drawn at the same scale.
    """
    img = np.zeros((3, size, size))
    if len(points) == 0:
        return img
    c = points.mean(axis=0)
    scale = (size - 1) / (2 * extent)
    mid = (size - 1) / 2
    rel = points - c
    views = (
        (rel[:, 2] * scale + mid, rel[:, 0] * scale + mid),  # top
        (rel[:, 2] * scale + mid, mid - rel[:, 1] * scale),  # front
        (rel[:, 0] * scale + mid, mid - rel[:, 1] * scale),  # side
    )
    for k, (u, v) in enumerate(views):
        img[k] = _draw(u, v, size)
    return img


def _draw(u: np.ndarray, v: np.ndarray, size: int) -> np.ndarray:
    img = np.zeros((size, size))
    if len(u) == 1:
        us, vs = u, v
    else:
        steps = np.maximum(1, np.ceil(np.hypot(np.diff(u), np.diff(v))).astype(int))
        us, vs = [], []
        for k, m in enumerate(steps):
            frac = np.linspace(0.0, 1.0, m, endpoint=False)
            us.append(u[k] + (u[k + 1] - u[k]) * frac)
            vs.append(v[k] + (v[k + 1] - v[k]) * frac)
        us, vs = np.concatenate(us), np.concatenate(vs)
    ui = np.clip(np.round(us).astype(int), 0, size - 1)
    vi = np.clip(np.round(vs).astype(int), 0, size - 1)
    img[vi, ui] = 1.0  # binary stroke image, as Ding (2023)
    return img


# ---------------------------------------------------------------------------
# embeddings
# ---------------------------------------------------------------------------


def torch_available() -> bool:
    if os.environ.get("PALPATION_NO_TORCH") == "1":
        return False
    try:
        import torch  # noqa: F401
    except Exception:
        return False
    return True


def embed_pca(images: np.ndarray, n_components: int = CAE_LATENT) -> tuple[np.ndarray, dict]:
    """Eigen-image embedding: PCA of the flattened images (Turk & Pentland 1991)."""
    from sklearn.decomposition import PCA

    X = images.reshape(len(images), -1)
    k = int(max(1, min(n_components, len(X) - 1, X.shape[1])))
    if len(X) < 2:
        return np.zeros((len(X), 1)), {"method": "pca", "n_components": 0, "explained_variance": 0.0}
    pca = PCA(n_components=k, random_state=SEED)
    Z = pca.fit_transform(X)
    return Z, {"method": "pca", "n_components": k, "explained_variance": round(float(pca.explained_variance_ratio_.sum()), 4)}


def embed_cae(images: np.ndarray, latent: int = CAE_LATENT, epochs: int = CAE_EPOCHS) -> tuple[np.ndarray, dict]:
    """Convolutional autoencoder embedding (Masci et al. 2011), the model family Ding (2023) used.

    Encoder: three stride-2 3x3 convolutions (16, 32, 64 channels) then a
    linear layer to ``latent`` units; mirrored decoder; MSE loss; Adam. Small
    random shifts of the input are the only augmentation. Deterministic for a
    fixed seed on CPU.
    """
    import torch
    from torch import nn

    torch.manual_seed(SEED)
    n, c, h, w = images.shape
    X = torch.tensor(images, dtype=torch.float32)

    class CAE(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.enc = nn.Sequential(
                nn.Conv2d(c, 16, 3, stride=2, padding=1), nn.ReLU(),
                nn.Conv2d(16, 32, 3, stride=2, padding=1), nn.ReLU(),
                nn.Conv2d(32, 64, 3, stride=2, padding=1), nn.ReLU(),
                nn.Flatten(), nn.Linear(64 * (h // 8) * (w // 8), latent),
            )
            self.dec_lin = nn.Linear(latent, 64 * (h // 8) * (w // 8))
            self.dec = nn.Sequential(
                nn.ReLU(),
                nn.ConvTranspose2d(64, 32, 4, stride=2, padding=1), nn.ReLU(),
                nn.ConvTranspose2d(32, 16, 4, stride=2, padding=1), nn.ReLU(),
                nn.ConvTranspose2d(16, c, 4, stride=2, padding=1), nn.Sigmoid(),
            )

        def forward(self, x):  # type: ignore[no-untyped-def]
            z = self.enc(x)
            y = self.dec(self.dec_lin(z).view(-1, 64, h // 8, w // 8))
            return z, y

    model = CAE()
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.MSELoss()
    batch = min(64, n)
    gen = torch.Generator().manual_seed(SEED)
    last = 0.0
    model.train()
    for _ in range(epochs):
        perm = torch.randperm(n, generator=gen)
        for s in range(0, n, batch):
            xb = X[perm[s : s + batch]]
            shift = torch.randint(-2, 3, (2,), generator=gen)
            xb = torch.roll(xb, shifts=(int(shift[0]), int(shift[1])), dims=(2, 3))
            _, y = model(xb)
            loss = loss_fn(y, xb)
            opt.zero_grad()
            loss.backward()
            opt.step()
            last = float(loss.item())
    model.eval()
    with torch.no_grad():
        Z = model.enc(X).numpy()
    return Z, {"method": "cae", "n_components": latent, "epochs": epochs, "final_loss": round(last, 5)}


def embed(images: np.ndarray, allow_cae: bool = True) -> tuple[np.ndarray, dict]:
    """CAE when PyTorch is installed and there are enough images, else PCA."""
    if allow_cae and torch_available() and len(images) >= 16:
        try:
            return embed_cae(images)
        except Exception as exc:  # pragma: no cover - depends on the local torch build
            Z, info = embed_pca(images)
            info["fallback_from"] = f"cae failed: {exc}"
            return Z, info
    Z, info = embed_pca(images)
    if not torch_available():
        info["note"] = "PyTorch not installed; install requirements-ml.txt for the convolutional autoencoder"
    return Z, info


# ---------------------------------------------------------------------------
# clustering helpers
# ---------------------------------------------------------------------------


def kmeans_silhouette(Z: np.ndarray, k_range: tuple[int, int]) -> tuple[np.ndarray, dict]:
    """k-means with k chosen by the mean silhouette (Rousseeuw 1987) over ``k_range``."""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    n = len(Z)
    best = None
    scores = {}
    for k in range(k_range[0], k_range[1] + 1):
        if k >= n or k < 2:
            continue
        km = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(Z)
        if len(set(km.labels_)) < 2:
            continue
        sc = float(silhouette_score(Z, km.labels_))
        scores[k] = round(sc, 4)
        if best is None or sc > best[0]:
            best = (sc, k, km.labels_)
    if best is None:
        return np.zeros(n, dtype=int), {"k": 1, "silhouette": None, "silhouette_by_k": {}}
    return best[2].astype(int), {"k": best[1], "silhouette": round(best[0], 4), "silhouette_by_k": scores}


def cluster_distance_matrix(D: np.ndarray, k_range: tuple[int, int]) -> tuple[np.ndarray, dict]:
    """Average-linkage agglomerative clustering of a precomputed distance matrix, k by silhouette."""
    from sklearn.cluster import AgglomerativeClustering
    from sklearn.metrics import silhouette_score

    n = len(D)
    best = None
    scores = {}
    for k in range(k_range[0], k_range[1] + 1):
        if k >= n or k < 2:
            continue
        labels = AgglomerativeClustering(n_clusters=k, metric="precomputed", linkage="average").fit_predict(D)
        if len(set(labels)) < 2:
            continue
        sc = float(silhouette_score(D, labels, metric="precomputed"))
        scores[k] = round(sc, 4)
        if best is None or sc > best[0]:
            best = (sc, k, labels)
    if best is None:
        return np.zeros(n, dtype=int), {"k": 1, "silhouette": None, "silhouette_by_k": {}}
    return best[2].astype(int), {"k": best[1], "silhouette": round(best[0], 4), "silhouette_by_k": scores}


def mds_2d(D: np.ndarray) -> np.ndarray:
    """Classical (Torgerson) multidimensional scaling of a distance matrix to two coordinates."""
    n = len(D)
    if n < 3:
        return np.zeros((n, 2))
    J = np.eye(n) - np.ones((n, n)) / n
    Bm = -0.5 * J @ (D**2) @ J
    w, v = np.linalg.eigh(Bm)
    order = np.argsort(w)[::-1][:2]
    w2 = np.clip(w[order], 0, None)
    return v[:, order] * np.sqrt(w2)[None, :]


# ---------------------------------------------------------------------------
# distances
# ---------------------------------------------------------------------------


def dtw(a: np.ndarray, b: np.ndarray) -> float:
    """Dynamic time warping distance between two ``[n, d]`` tracks (Sakoe & Chiba 1978), normalised by path length."""
    n, m = len(a), len(b)
    if n == 0 or m == 0:
        return float("inf")
    cost = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0.0
    for i in range(1, n + 1):
        ci = cost[i - 1]
        for j in range(1, m + 1):
            D[i, j] = ci[j - 1] + min(D[i - 1, j], D[i, j - 1], D[i - 1, j - 1])
    return float(D[n, m] / (n + m))


def resample_time(points: np.ndarray, n: int = DTW_POINTS) -> np.ndarray:
    """``n`` points evenly spaced along the sample index (time) of a track."""
    if len(points) == 0:
        return np.zeros((0, points.shape[1] if points.ndim == 2 else 2))
    if len(points) == 1:
        return np.repeat(points, n, axis=0)
    src = np.linspace(0, 1, len(points))
    dst = np.linspace(0, 1, n)
    return np.stack([np.interp(dst, src, points[:, k]) for k in range(points.shape[1])], axis=1)


def hellinger(p: np.ndarray, q: np.ndarray) -> float:
    return float(np.sqrt(0.5 * ((np.sqrt(p) - np.sqrt(q)) ** 2).sum()))


# ---------------------------------------------------------------------------
# the cross-session analysis
# ---------------------------------------------------------------------------


def analyse_sessions(inputs: list[dict], allow_cae: bool = True) -> dict:
    """Motifs and similarity for a list of sessions.

    Each input dict has ``session_id``, ``timestamps``, ``positions``
    ``[n, 2, 3]``, ``forces`` ``[n, 2]``, ``centres`` and ``region_string``
    (from :func:`patterns.analyse`). Returns a dict matching
    ``schemas.SimilarityResponse``.
    """
    ids = [s["session_id"] for s in inputs]
    n = len(ids)
    notes: list[str] = []
    # per-session tracks
    tracks, session_imgs, win_imgs, win_meta = [], [], [], []
    for k, s in enumerate(inputs):
        t = np.asarray(s["timestamps"], dtype=float)
        active, _ = P.active_mask(s["forces"], s["positions"], s["centres"])
        idx, pos, _f = P.combined_track(s["positions"], s["forces"], active)
        dt = P._frame_dt(t)
        rate = float(1.0 / np.median(dt)) if dt.size and np.median(dt) > 0 else 12.0
        tracks.append((idx, pos, t))
        session_imgs.append(np.stack([P.rasterise(pos, dt[idx] if idx.size else None, v, 32) for v in P.VIEW_BOUNDS]))
        for a, b in windows(idx, t, rate):
            win_imgs.append(window_image(pos[a:b]))
            win_meta.append({"session": k, "t_start": float(t[idx[a]] - t[0]), "t_end": float(t[idx[b - 1]] - t[0])})

    # 1. motifs over windows
    motif: dict[str, Any] = {"n_windows": len(win_imgs), "window_s": WINDOW_S, "stride": WINDOW_STRIDE, "image_size": MOTIF_SIZE}
    hist = np.zeros((n, 1))
    labels = np.zeros(len(win_imgs), dtype=int)
    if len(win_imgs) >= 4:
        W = np.stack(win_imgs)
        Z, info = embed(W, allow_cae)
        labels, cinfo = kmeans_silhouette(Z, MOTIF_K_RANGE)
        kk = int(labels.max()) + 1 if labels.size else 1
        hist = np.zeros((n, kk))
        for m, lab in zip(win_meta, labels):
            hist[m["session"], lab] += 1
        counts = hist.copy()
        hist = hist / np.clip(hist.sum(axis=1, keepdims=True), 1, None)
        # a representative image per cluster: the window closest to its centroid
        reps = []
        for c in range(kk):
            members = np.where(labels == c)[0]
            if members.size == 0:
                reps.append(None)
                continue
            centre = Z[members].mean(axis=0)
            j = members[np.argmin(np.linalg.norm(Z[members] - centre, axis=1))]
            reps.append({"session_id": ids[win_meta[j]["session"]], "t_start": round(win_meta[j]["t_start"], 2), "t_end": round(win_meta[j]["t_end"], 2), "views": {v: P.png_b64(W[j][i]) for i, v in enumerate(_MOTIF_VIEWS)}})
        motif.update({"embedding": info, "clustering": cinfo, "k": kk, "cluster_sizes": counts.sum(axis=0).astype(int).tolist(), "representatives": reps})
        motif["timelines"] = {
            sid: [{"t_start": round(m["t_start"], 2), "t_end": round(m["t_end"], 2), "cluster": int(lab)} for m, lab in zip(win_meta, labels) if m["session"] == k]
            for k, sid in enumerate(ids)
        }
        motif["histograms"] = {sid: np.round(hist[k], 4).tolist() for k, sid in enumerate(ids)}
    else:
        notes.append("too few windows for motif clustering")
        motif.update({"embedding": {"method": "none"}, "clustering": {"k": 1}, "k": 1, "cluster_sizes": [], "representatives": [], "timelines": {}, "histograms": {}})

    # 2. session distances
    methods: dict[str, dict] = {}
    if n >= 2:
        D_motif = np.array([[hellinger(hist[i], hist[j]) for j in range(n)] for i in range(n)])
        methods["motif"] = _summarise(D_motif, ids, "Hellinger distance between motif histograms (Ding 2023 windows, CAE/PCA + k-means)")
        S = np.stack(session_imgs)
        Zs, sinfo = embed_pca(S, n_components=min(8, n - 1))
        D_shape = np.linalg.norm(Zs[:, None, :] - Zs[None, :, :], axis=2)
        if D_shape.max() > 0:
            D_shape = D_shape / D_shape.max()
        methods["shape"] = _summarise(D_shape, ids, f"Euclidean distance between PCA eigen-image embeddings of the whole-session views ({sinfo['n_components']} components, {sinfo['explained_variance']:.0%} variance; Turk & Pentland 1991)")
        rs = []
        for idx, pos, t in tracks:
            xz = pos[:, [0, 2]] if idx.size else np.zeros((0, 2))
            sm = P.smooth_track(xz, 12) if len(xz) > 48 else xz
            rs.append(resample_time(sm, DTW_POINTS))
        D_path = np.zeros((n, n))
        for i in range(n):
            for j in range(i + 1, n):
                d = dtw(rs[i], rs[j]) if len(rs[i]) and len(rs[j]) else 0.0
                D_path[i, j] = D_path[j, i] = d if np.isfinite(d) else 0.0
        methods["path"] = _summarise(D_path, ids, f"dynamic time warping between smoothed top-view tracks resampled to {DTW_POINTS} points, mm per step (Sakoe & Chiba 1978; Berndt & Clifford 1994)")
        strings = [s.get("region_string", "") for s in inputs]
        D_seq = np.zeros((n, n))
        for i in range(n):
            for j in range(i + 1, n):
                L = max(len(strings[i]), len(strings[j]), 1)
                D_seq[i, j] = D_seq[j, i] = P.levenshtein(strings[i], strings[j]) / L
        methods["sequence"] = _summarise(D_seq, ids, "normalised Levenshtein distance between region-visit strings (ScanMatch-style, Cristino et al. 2010)")
    else:
        notes.append("at least two sessions are needed for similarity")

    return {
        "session_ids": ids,
        "motifs": motif,
        "methods": methods,
        "notes": notes,
        "references": REFERENCES,
    }


def _summarise(D: np.ndarray, ids: list[str], description: str) -> dict:
    labels, cinfo = cluster_distance_matrix(D, SESSION_K_RANGE)
    xy = mds_2d(D)
    nearest = {}
    for i, sid in enumerate(ids):
        order = [j for j in np.argsort(D[i]) if j != i][:3]
        nearest[sid] = [{"session_id": ids[j], "distance": round(float(D[i, j]), 4)} for j in order]
    return {
        "description": description,
        "distances": np.round(D, 4).tolist(),
        "clusters": {sid: int(c) for sid, c in zip(ids, labels)},
        "clustering": cinfo,
        "map": {sid: [round(float(xy[i, 0]), 3), round(float(xy[i, 1]), 3)] for i, sid in enumerate(ids)},
        "nearest": nearest,
    }
