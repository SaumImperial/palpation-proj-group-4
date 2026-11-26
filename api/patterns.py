"""Module C: search-pattern analysis of one examination.

Everything here works on module B outputs only (cleaned finger positions,
glitch-clipped forces, palpation sites) plus the breast-centre estimates of
the model. It never touches the pressure pad.

The examination is cut into smaller parts and each part is described with
established, citable measures (see ``docs/analysis.md``, "Methods"):

* **Regions** (Saslow et al. 2004): every contact frame is assigned to one of
  five regions of the nearer breast (centre, four quadrants) or to the
  periphery, giving a region sequence like an eye-tracking scanpath.
* **Sequence by area**: the region sequence is summarised as a first-order
  Markov transition matrix with Krejtz et al.'s (2015) transition and
  stationary entropies, revisit counts and the order of first visits.
* **Directions** (circular statistics, Fisher 1993; Berens 2009): heading
  angles of the fingertip in the top view, a 16-bin rose, the circular mean,
  the axial (orientation) resultant length, and the share of motion that is
  tangential or radial with respect to the breast centre, from which a
  provisional strip / circular / radial / mixed label is derived (the three
  patterns taught for clinical breast examination, Saslow et al. 2004).
* **Segments**: episodes separated by lifts of the hand longer than
  ``PAUSE_GAP_S`` or by a change of breast, and three equal phases of contact
  time (early / middle / late), each with the same statistics so that the
  pattern can be followed through the examination.
* **Trajectory images**: the contact trajectory rasterised into three
  orthographic views at a fixed scale, the representation the previous
  analysis of this data used for a convolutional autoencoder (Ding 2023; see
  :mod:`api.ml` for the embedding, clustering and similarity).

Direction conventions (trakSTAR frame, lab readme): ``x`` runs head to feet,
``y`` up, ``z`` across the body. In the top view ``z`` is drawn to the right
and ``x`` downwards, so a heading of 0 deg means moving towards +z (to the
right of the top view) and 90 deg means towards the feet. Breasts are named by
the sign of ``z`` (``neg_z`` / ``pos_z``); which one is the patient's left is
an assumption recorded in the response until the lab confirms it.
"""

from __future__ import annotations

import base64
import struct
import zlib
from typing import Sequence

import numpy as np

from .processing import PRESSURE_BANDS_N

CONTACT_N = PRESSURE_BANDS_N[0][1]
CENTRE_RADIUS_MM = 20.0  # within this of the breast centre counts as the central (nipple) region
BREAST_RADIUS_MM = 95.0  # beyond this from the nearer centre is periphery (axillary tail, off the mound)
PAUSE_GAP_S = 3.0  # a lift of both fingers longer than this splits the exam into episodes
MIN_EPISODE_S = 2.0  # shorter bursts are merged into their neighbour
MIN_CONTACT_FRAMES = 60  # below this (5 s at 12 Hz) the force channel is not trusted and motion is used instead
STEP_MM = 4.0  # arc-length resampling step before heading statistics (removes dwell bias)
SMOOTH_S = 2.0  # moving-average window that removes the small circles made at each site before the macro-pattern headings
N_HEADING_BINS = 16
QUADRANT_NAMES = ("upper_outer", "upper_inner", "lower_outer", "lower_inner")
REGION_KINDS = ("centre",) + QUADRANT_NAMES + ("under",)  # under = beneath the lifted mound (analysis.under_mound_mask)
BREAST_KEYS = ("neg_z", "pos_z")  # keys of analysis.breast_centres()
PERIPHERY = "periphery"
# Provisional thresholds for the pattern label; see docs/analysis.md.
STRIP_AXIAL_MIN = 0.30
CIRCULAR_MIN = 0.20
RADIAL_MIN = 0.20

# Fixed world bounds (mm) so every session's image is drawn at one scale.
VIEW_BOUNDS = {
    "top": (("z", -240.0, 240.0), ("x", -190.0, 230.0)),  # plot x = z, plot y = x (head at the top)
    "front": (("z", -240.0, 240.0), ("y", 220.0, 0.0)),  # looking from the feet: z across, y up
    "side": (("x", -190.0, 230.0), ("y", 220.0, 0.0)),  # looking from the patient's side: x across, y up
}
IMAGE_SIZE = 64

REFERENCES = {
    "saslow2004": "Saslow D. et al. (2004) Clinical breast examination: practical recommendations for optimizing performance and reporting. CA Cancer J Clin 54:327-344. doi:10.3322/canjclin.54.6.327",
    "krejtz2015": "Krejtz K. et al. (2015) Gaze transition entropy. ACM Trans Appl Percept 13(1):4. doi:10.1145/2834121",
    "fisher1993": "Fisher N.I. (1993) Statistical Analysis of Circular Data. Cambridge University Press. doi:10.1017/CBO9780511564345",
    "berens2009": "Berens P. (2009) CircStat: a MATLAB toolbox for circular statistics. J Stat Softw 31(10). doi:10.18637/jss.v031.i10",
    "cristino2010": "Cristino F. et al. (2010) ScanMatch: a novel method for comparing fixation sequences. Behav Res Methods 42:692-700. doi:10.3758/BRM.42.3.692",
    "datta2001": "Datta V. et al. (2001) The use of electromagnetic motion tracking analysis to objectively measure open surgical skill in the laboratory-based model. J Am Coll Surg 193:479-485. doi:10.1016/S1072-7515(01)01041-9",
    "ding2023": "Ding R. (2023) Machine learning analysis of palpation patterns during clinical breast examination. MSc report, Imperial College London (SiMMS).",
}


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _frame_dt(t: np.ndarray) -> np.ndarray:
    if len(t) < 2:
        return np.ones(len(t))
    dt = np.diff(t, append=t[-1])
    dt[-1] = dt[-2]
    return dt


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Contiguous True runs of ``mask`` as ``(start, end)`` with ``end`` inclusive."""
    out: list[tuple[int, int]] = []
    start = None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(mask) - 1))
    return out


def resample_by_arc_length(points: np.ndarray, step_mm: float = STEP_MM) -> np.ndarray:
    """Points ``[k, 2]`` re-sampled every ``step_mm`` along the polyline.

    Heading statistics are taken on this curve so a long dwell at one site
    does not count more than a stroke of the same length (Fisher 1993,
    section 2.2 on weighting).
    """
    if len(points) < 2:
        return points
    seg = np.linalg.norm(np.diff(points, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    if s[-1] < step_mm:
        return points[[0, -1]]
    grid = np.arange(0.0, s[-1], step_mm)
    xs = np.interp(grid, s, points[:, 0])
    ys = np.interp(grid, s, points[:, 1])
    return np.stack([xs, ys], axis=1)


# ---------------------------------------------------------------------------
# frame selection: contact when the force channel is trustworthy, else motion
# ---------------------------------------------------------------------------


def active_mask(forces: np.ndarray, positions: np.ndarray, centres: dict[str, np.ndarray] | None) -> tuple[np.ndarray, str]:
    """Frames the analysis is built on, per finger ``[n, n_fingers]``, and the source used.

    ``contact`` when at least ``MIN_CONTACT_FRAMES`` frames of either finger
    are above the contact force; otherwise ``motion``: frames in which the
    fingertip lies over a breast mound (within ``BREAST_RADIUS_MM`` of a
    centre in the top view) and is moving, so sessions whose force sensor
    failed still get a pattern, flagged as such.
    """
    contact = forces >= CONTACT_N
    if contact.sum() >= MIN_CONTACT_FRAMES or centres is None:
        return contact, "contact"
    cs = np.stack(list(centres.values()))
    out = np.zeros(contact.shape, dtype=bool)
    for finger in range(positions.shape[1]):
        P = positions[:, finger, :]
        d = np.linalg.norm(P[:, None, [0, 2]] - cs[None, :, [0, 2]], axis=2).min(axis=1)
        speed = np.linalg.norm(np.diff(P[:, [0, 2]], axis=0, prepend=P[:1, [0, 2]]), axis=1)
        out[:, finger] = (d <= BREAST_RADIUS_MM) & (speed > 0.5)
    return out, "motion"


def combined_track(positions: np.ndarray, forces: np.ndarray, active: np.ndarray, return_pick: bool = False):
    """One ``[k]`` index list of active frames and the ``[k, 3]`` position and ``[k]`` force of the finger that leads.

    Per frame the finger with the larger force is used (or the moving one in
    motion mode), so the two hands' passes merge into a single path in time.
    """
    any_active = active.any(axis=1)
    idx = np.where(any_active)[0]
    if idx.size == 0:
        empty = (idx, np.zeros((0, 3)), np.zeros(0))
        return empty + (np.zeros(0, dtype=int),) if return_pick else empty
    pick = np.where(active[idx, 0] & ~active[idx, 1], 0, np.where(active[idx, 1] & ~active[idx, 0], 1, forces[idx].argmax(axis=1)))
    pos = positions[idx, pick, :]
    f = forces[idx, pick]
    return (idx, pos, f, pick) if return_pick else (idx, pos, f)


# ---------------------------------------------------------------------------
# regions and sequence by area
# ---------------------------------------------------------------------------


def region_of(points_xz: np.ndarray, centres: dict[str, np.ndarray] | None, under: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Region label and breast key for each top-view point ``[k, 2]`` (x, z).

    Labels are ``"<breast>:<kind>"`` with kind in :data:`REGION_KINDS` or
    :data:`PERIPHERY` (more than ``BREAST_RADIUS_MM`` from either centre).
    "Upper" is towards the head (smaller x); "outer" is further from the
    midline than the centre (larger |z|). Quadrants follow Saslow et al. (2004).
    ``under`` (``[k]`` bool, from :func:`analysis.under_mound_mask`) overrides
    the kind with ``"under"``: the fingertip is beneath the lifted mound.
    """
    n = len(points_xz)
    if centres is None or n == 0:
        return np.array([PERIPHERY] * n, dtype=object), np.array([""] * n, dtype=object)
    keys = list(centres.keys())
    cs = np.stack([centres[k] for k in keys])
    d = np.linalg.norm(points_xz[:, None, :] - cs[None, :, [0, 2]], axis=2)
    nearest = d.argmin(axis=1)
    dist = d[np.arange(n), nearest]
    c = cs[nearest]
    upper = points_xz[:, 0] < c[:, 0]
    outer = np.abs(points_xz[:, 1]) > np.abs(c[:, 2])
    kind = np.where(upper & outer, "upper_outer", np.where(upper & ~outer, "upper_inner", np.where(~upper & outer, "lower_outer", "lower_inner"))).astype(object)
    kind[dist <= CENTRE_RADIUS_MM] = "centre"
    if under is not None:
        kind[np.asarray(under, dtype=bool)] = "under"
    breast = np.array([keys[i] for i in nearest], dtype=object)
    labels = np.array([f"{b}:{k}" for b, k in zip(breast, kind)], dtype=object)
    labels[(dist > BREAST_RADIUS_MM) & (kind != "under")] = PERIPHERY
    return labels, breast


def collapse_runs(labels: Sequence[str], t_start: np.ndarray, t_end: np.ndarray) -> list[dict]:
    """Consecutive equal labels merged into one visit with its time span and sample count."""
    out: list[dict] = []
    for lab, a, b in zip(labels, t_start, t_end):
        if out and out[-1]["region"] == lab:
            out[-1]["t_end"] = float(b)
            out[-1]["n"] += 1
        else:
            out.append({"region": str(lab), "t_start": float(a), "t_end": float(b), "n": 1})
    return out


def clean_visits(visits: list[dict], min_s: float = 0.25, min_n: int = 3) -> list[dict]:
    """Drop flickers (visits shorter than ``min_s`` with fewer than ``min_n`` samples) and re-merge neighbours."""
    kept = [v for v in visits if v["t_end"] - v["t_start"] >= min_s or v["n"] >= min_n] or visits
    out: list[dict] = []
    for v in kept:
        if out and out[-1]["region"] == v["region"]:
            out[-1]["t_end"] = v["t_end"]
            out[-1]["n"] += v["n"]
        else:
            out.append(dict(v))
    return out


def transition_matrix(visits: list[dict], regions: list[str]) -> dict:
    """First-order Markov transitions between consecutive visits and Krejtz et al.'s (2015) entropies.

    ``counts[i][j]`` is the number of moves from ``regions[i]`` to
    ``regions[j]``. Transition entropy ``H_t`` is the stationary-weighted mean
    of the row entropies; stationary entropy ``H_s`` is the entropy of the
    visit distribution. Both are in bits and normalised by ``log2(n_regions)``
    as well, so sessions with different region sets compare.
    """
    idx = {r: i for i, r in enumerate(regions)}
    k = len(regions)
    counts = np.zeros((k, k), dtype=int)
    seq = [v["region"] for v in visits if v["region"] in idx]
    for a, b in zip(seq[:-1], seq[1:]):
        counts[idx[a], idx[b]] += 1
    row_sum = counts.sum(axis=1, keepdims=True)
    probs = np.divide(counts, row_sum, out=np.zeros_like(counts, dtype=float), where=row_sum > 0)
    visited = np.bincount([idx[s] for s in seq], minlength=k).astype(float)
    pi = visited / visited.sum() if visited.sum() else np.zeros(k)
    with np.errstate(divide="ignore", invalid="ignore"):
        row_h = -np.nansum(np.where(probs > 0, probs * np.log2(probs), 0.0), axis=1)
        h_s = float(-np.nansum(np.where(pi > 0, pi * np.log2(pi), 0.0)))
    h_t = float((pi * row_h).sum())
    norm = float(np.log2(k)) if k > 1 else 1.0
    return {
        "regions": list(regions),
        "counts": counts.tolist(),
        "probabilities": np.round(probs, 4).tolist(),
        "n_transitions": int(counts.sum()),
        "transition_entropy_bits": round(h_t, 4),
        "stationary_entropy_bits": round(h_s, 4),
        "transition_entropy_norm": round(h_t / norm, 4) if norm else 0.0,
        "stationary_entropy_norm": round(h_s / norm, 4) if norm else 0.0,
    }


def sequence_summary(visits: list[dict], dt_by_region: dict[str, float]) -> dict:
    """Order of first visits, revisits and dwell per region for a visit list."""
    first_order: list[str] = []
    revisits = 0
    for v in visits:
        if v["region"] in first_order:
            revisits += 1
        else:
            first_order.append(v["region"])
    return {
        "n_visits": len(visits),
        "n_regions_visited": len(first_order),
        "first_visit_order": first_order,
        "revisits": revisits,
        "dwell_s": {k: round(float(v), 2) for k, v in sorted(dt_by_region.items())},
        "string": " > ".join(_short(v["region"]) for v in visits),
    }


_SHORT = {"centre": "C", "upper_outer": "UO", "upper_inner": "UI", "lower_outer": "LO", "lower_inner": "LI", "under": "U"}


def _short(region: str) -> str:
    if region == PERIPHERY:
        return "P"
    breast, kind = region.split(":")
    return ("L" if breast == "pos_z" else "R") + _SHORT.get(kind, "?")


def region_string(visits: list[dict]) -> str:
    """One character per visit for string-edit comparison (ScanMatch-style, Cristino et al. 2010)."""
    alphabet = {PERIPHERY: "p"}
    for i, b in enumerate(BREAST_KEYS):
        for j, k in enumerate(REGION_KINDS):
            alphabet[f"{b}:{k}"] = chr(ord("A") + i * len(REGION_KINDS) + j)
    return "".join(alphabet.get(v["region"], "?") for v in visits)


def levenshtein(a: str, b: str) -> int:
    """Edit distance between two region strings (Levenshtein 1966, as used for scanpaths)."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# ---------------------------------------------------------------------------
# directions
# ---------------------------------------------------------------------------


def smooth_track(points: np.ndarray, n: int) -> np.ndarray:
    """Centred moving average over ``n`` samples (the lab's own pre-filter, with a longer window)."""
    n = min(int(n), len(points) // 4)  # short parts keep at least a few samples after smoothing
    if n <= 1:
        return points
    k = np.ones(n) / n
    return np.stack([np.convolve(points[:, i], k, mode="valid") for i in range(points.shape[1])], axis=1)


def heading_stats(points_xz: np.ndarray, centre_xz: np.ndarray | None, smooth_n: int = 0) -> dict:
    """Circular statistics of the fingertip's heading on an arc-length resampled track.

    With ``smooth_n`` > 1 the track is first smoothed by a moving average so
    the headings describe the macro search pattern (strips, circles, spokes)
    rather than the small circular motions made at each site; ``tortuosity``
    (raw over smoothed path length) then measures how much of that local
    circling there was.

    Headings are ``atan2(dx, dz)`` in degrees: 0 = towards +z (right of the top
    view), 90 = towards the feet (+x), 180 / -180 = towards -z, -90 = towards
    the head. Returns the rose histogram, the circular mean and resultant
    length (Fisher 1993, 2.3.1), the axial resultant length and mean axis
    (angles doubled, Fisher 1993, 2.3.4; Berens 2009), reversals along the
    dominant axis, and the shares of motion tangential and radial to the
    breast centre with the signed rotation sense (positive = anticlockwise in
    the top view as drawn).
    """
    raw_len = float(np.linalg.norm(np.diff(points_xz, axis=0), axis=1).sum()) if len(points_xz) > 1 else 0.0
    pts = resample_by_arc_length(smooth_track(points_xz, smooth_n))
    if len(pts) < 3:
        return _empty_heading()
    d = np.diff(pts, axis=0)
    ang = np.arctan2(d[:, 0], d[:, 1])  # dx over dz
    n = len(ang)
    rose, edges = np.histogram(np.degrees(ang), bins=N_HEADING_BINS, range=(-180.0, 180.0))
    C, S = np.cos(ang).mean(), np.sin(ang).mean()
    r_bar = float(np.hypot(C, S))
    mean_dir = float(np.degrees(np.arctan2(S, C)))
    C2, S2 = np.cos(2 * ang).mean(), np.sin(2 * ang).mean()
    r_axial = float(np.hypot(C2, S2))
    mean_axis = float(np.degrees(np.arctan2(S2, C2)) / 2.0)  # in (-90, 90]
    # share of path along the head-feet axis (within 30 deg of it) and across
    along_x = np.abs(np.sin(ang))  # |component| along x
    head_feet_share = float((along_x > np.cos(np.radians(30.0))).mean())
    across_share = float((along_x < np.sin(np.radians(30.0))).mean())
    # reversals: sign changes of the step along the dominant axis
    axis_vec = np.array([np.sin(np.radians(mean_axis)), np.cos(np.radians(mean_axis))])  # (dx, dz) unit
    proj = d @ axis_vec
    sign = np.sign(proj)
    sign = sign[sign != 0]
    reversals = int((np.diff(sign) != 0).sum()) if sign.size > 1 else 0
    out = {
        "n_steps": int(n),
        "path_length_mm": round(float(np.linalg.norm(d, axis=1).sum()), 1),
        "bin_edges_deg": [float(e) for e in edges],
        "rose_counts": rose.astype(int).tolist(),
        "rose_share": np.round(rose / max(1, rose.sum()), 4).tolist(),
        "mean_direction_deg": round(mean_dir, 1),
        "resultant_length": round(r_bar, 4),
        "mean_axis_deg": round(mean_axis, 1),
        "axial_resultant_length": round(r_axial, 4),
        "head_feet_share": round(head_feet_share, 4),
        "across_share": round(across_share, 4),
        "reversals": reversals,
        "reversals_per_100mm": round(100.0 * reversals / max(1e-9, float(np.linalg.norm(d, axis=1).sum())), 3),
        "tortuosity": round(raw_len / max(1e-9, float(np.linalg.norm(d, axis=1).sum())), 3) if smooth_n > 1 else 1.0,
    }
    if centre_xz is not None:
        mid = (pts[:-1] + pts[1:]) / 2.0 - centre_xz[None, :]
        rad = np.linalg.norm(mid, axis=1)
        ok = rad > 1e-6
        u = mid[ok] / rad[ok, None]
        v = d[ok]
        vn = np.linalg.norm(v, axis=1)
        okv = vn > 1e-9
        u, v, vn = u[okv], v[okv], vn[okv]
        if len(v) >= 3:
            cos_r = (u * v).sum(axis=1) / vn  # radial component
            cross = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]  # (dx, dz) cross -> sense of rotation
            sin_t = cross / vn
            radial_share = float(np.abs(cos_r).mean())
            tangential_share = float(np.abs(sin_t).mean())
            rotation_sense = float(np.sign(cross).mean())  # +1 consistent one way, 0 mixed
            out.update(
                {
                    "radial_share": round(radial_share, 4),
                    "tangential_share": round(tangential_share, 4),
                    "rotation_consistency": round(abs(rotation_sense), 4),
                    "rotation_sense": "anticlockwise" if rotation_sense > 0.15 else "clockwise" if rotation_sense < -0.15 else "mixed",
                    "mean_radius_mm": round(float(rad[ok].mean()), 1),
                }
            )
    return out


def _empty_heading() -> dict:
    return {
        "n_steps": 0,
        "path_length_mm": 0.0,
        "bin_edges_deg": [float(e) for e in np.linspace(-180.0, 180.0, N_HEADING_BINS + 1)],
        "rose_counts": [0] * N_HEADING_BINS,
        "rose_share": [0.0] * N_HEADING_BINS,
        "mean_direction_deg": 0.0,
        "resultant_length": 0.0,
        "mean_axis_deg": 0.0,
        "axial_resultant_length": 0.0,
        "head_feet_share": 0.0,
        "across_share": 0.0,
        "reversals": 0,
        "reversals_per_100mm": 0.0,
        "tortuosity": 1.0,
    }


def pattern_scores(h: dict) -> dict:
    """Strip / circular / radial scores in [0, 1] and a provisional label.

    * strip: axial resultant length (one dominant axis of motion) scaled by
      how often the finger reverses along it (lawn-mower strokes),
    * circular: tangential share minus radial share, times rotation
      consistency (steady circling around the breast centre),
    * radial: radial share minus tangential share (spokes in and out of the
      centre, the wedge pattern).

    Thresholds :data:`STRIP_AXIAL_MIN`, :data:`CIRCULAR_MIN`, :data:`RADIAL_MIN`
    are provisional; everything else is "mixed".
    """
    if h["n_steps"] < 6:
        return {"strip": 0.0, "circular": 0.0, "radial": 0.0, "label": "too short", "confidence": 0.0}
    strip = float(h["axial_resultant_length"]) * min(1.0, 0.5 + float(h["reversals_per_100mm"]))
    circ = max(0.0, float(h.get("tangential_share", 0.0)) - float(h.get("radial_share", 0.0))) * float(h.get("rotation_consistency", 0.0))
    radial = max(0.0, float(h.get("radial_share", 0.0)) - float(h.get("tangential_share", 0.0)))
    scores = {"strip": round(strip, 4), "circular": round(circ, 4), "radial": round(radial, 4)}
    label = "mixed"
    best = max(scores, key=scores.get)
    if best == "strip" and strip >= STRIP_AXIAL_MIN:
        label = "strip"
    elif best == "circular" and circ >= CIRCULAR_MIN:
        label = "circular"
    elif best == "radial" and radial >= RADIAL_MIN:
        label = "radial"
    ranked = sorted(scores.values(), reverse=True)
    confidence = round(float(ranked[0] - ranked[1]), 4) if label != "mixed" else 0.0
    return {**scores, "label": label, "confidence": confidence}


# ---------------------------------------------------------------------------
# segments
# ---------------------------------------------------------------------------


def _describe(idx: np.ndarray, pos: np.ndarray, f: np.ndarray, t: np.ndarray, dt: np.ndarray, labels: np.ndarray, breast: np.ndarray, centres: dict | None, sites: list[dict], t0: float, rate_hz: float = 12.0) -> dict:
    """Statistics of one part of the examination given its active frames."""
    if idx.size == 0:
        return {}
    ta, tb = float(t[idx[0]] - t0), float(t[idx[-1]] - t0)
    xz = pos[:, [0, 2]]
    counts = {}
    for b in breast:
        if b:
            counts[b] = counts.get(b, 0) + 1
    main_breast = max(counts, key=counts.get) if counts else None
    centre = np.asarray(centres[main_breast])[[0, 2]] if (centres and main_breast in centres) else None
    heading = heading_stats(xz, centre, smooth_n=int(round(SMOOTH_S * rate_hz)))
    dwell: dict[str, float] = {}
    for lab, w in zip(labels, dt[idx]):
        dwell[lab] = dwell.get(lab, 0.0) + float(w)
    visits = clean_visits(collapse_runs(labels, t[idx] - t0, t[idx] - t0))
    contact_f = f[f >= CONTACT_N]
    seg_sites = [s for s in sites if ta - 1e-6 <= s["t_start"] <= tb + 1e-6]
    duration = float(dt[idx].sum())
    return {
        "t_start": round(ta, 2),
        "t_end": round(tb, 2),
        "active_s": round(duration, 2),
        "breast": main_breast,
        "breast_share": round(counts.get(main_breast, 0) / max(1, len(breast)), 3) if main_breast else 0.0,
        "n_sites": len(seg_sites),
        "mean_force_n": round(float(contact_f.mean()), 3) if contact_f.size else 0.0,
        "peak_force_n": round(float(f.max()), 3) if f.size else 0.0,
        "path_length_mm": heading["path_length_mm"],
        "speed_mm_s": round(heading["path_length_mm"] / duration, 1) if duration > 0 else 0.0,
        "heading": heading,
        "pattern": pattern_scores(heading),
        "sequence": sequence_summary(visits, dwell),
    }


def episodes(idx: np.ndarray, t: np.ndarray, breast: np.ndarray) -> list[np.ndarray]:
    """Split active frame indices at pauses longer than ``PAUSE_GAP_S`` or a sustained change of breast."""
    if idx.size == 0:
        return []
    cuts = [0]
    for k in range(1, idx.size):
        if t[idx[k]] - t[idx[k - 1]] > PAUSE_GAP_S:
            cuts.append(k)
        elif breast[k] and breast[k - 1] and breast[k] != breast[k - 1]:
            # only cut when the new breast holds for at least 2 s of active frames
            ahead = breast[k : k + 24]
            if len(ahead) >= 12 and (ahead == breast[k]).mean() > 0.8:
                cuts.append(k)
    cuts.append(idx.size)
    parts = [np.arange(a, b) for a, b in zip(cuts[:-1], cuts[1:]) if b > a]
    # merge very short parts into the previous one
    merged: list[np.ndarray] = []
    carry: np.ndarray | None = None
    for p in parts:
        if carry is not None:
            p = np.concatenate([carry, p])
            carry = None
        span = t[idx[p[-1]]] - t[idx[p[0]]]
        if span < MIN_EPISODE_S and merged:
            merged[-1] = np.concatenate([merged[-1], p])
        elif span < MIN_EPISODE_S:
            carry = p
        else:
            merged.append(p)
    if carry is not None:
        if merged:
            merged[-1] = np.concatenate([merged[-1], carry])
        else:
            merged.append(carry)
    return merged


def phases(idx: np.ndarray, n: int = 3) -> list[np.ndarray]:
    """``n`` parts with equal numbers of active frames (early / middle / late)."""
    if idx.size == 0:
        return []
    return [p for p in np.array_split(np.arange(idx.size), n) if p.size]


PHASE_NAMES = ("early", "middle", "late")


# ---------------------------------------------------------------------------
# trajectory images
# ---------------------------------------------------------------------------


def rasterise(points: np.ndarray, weights: np.ndarray | None, view: str, size: int = IMAGE_SIZE) -> np.ndarray:
    """Dwell-weighted line drawing of a 3-D track ``[k, 3]`` in one orthographic view, ``[size, size]`` in [0, 1].

    Consecutive points are joined by densely sampled segments; each sample
    adds its weight (frame duration by default) to its pixel, then the image
    is log-compressed and scaled to [0, 1]. Fixed :data:`VIEW_BOUNDS` keep one
    scale for every session (Ding 2023 drew three such views per session).
    """
    (ax0, lo0, hi0), (ax1, lo1, hi1) = VIEW_BOUNDS[view]
    col = {"x": 0, "y": 1, "z": 2}
    img = np.zeros((size, size), dtype=np.float64)
    if len(points) == 0:
        return img
    u = (points[:, col[ax0]] - lo0) / (hi0 - lo0) * (size - 1)
    v = (points[:, col[ax1]] - lo1) / (hi1 - lo1) * (size - 1)
    w = np.ones(len(points)) if weights is None else np.asarray(weights, dtype=float)
    if len(points) == 1:
        us, vs, ws = u, v, w
    else:
        steps = np.maximum(1, np.ceil(np.hypot(np.diff(u), np.diff(v))).astype(int))
        us, vs, ws = [], [], []
        for k, m in enumerate(steps):
            frac = np.linspace(0.0, 1.0, m, endpoint=False)
            us.append(u[k] + (u[k + 1] - u[k]) * frac)
            vs.append(v[k] + (v[k + 1] - v[k]) * frac)
            ws.append(np.full(m, w[k] / m))
        us, vs, ws = np.concatenate(us), np.concatenate(vs), np.concatenate(ws)
    ui = np.clip(np.round(us).astype(int), 0, size - 1)
    vi = np.clip(np.round(vs).astype(int), 0, size - 1)
    np.add.at(img, (vi, ui), ws)
    if img.max() > 0:
        img = np.log1p(img / img[img > 0].mean())
        img /= img.max()
    return img


def png_bytes(gray: np.ndarray) -> bytes:
    """Encode a ``[h, w]`` array in [0, 1] as an 8-bit greyscale PNG (no third-party library)."""
    arr = np.round(np.clip(gray, 0.0, 1.0) * 255).astype(np.uint8)
    h, w = arr.shape
    raw = b"".join(b"\x00" + arr[r].tobytes() for r in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def png_b64(gray: np.ndarray) -> str:
    """Base64 text of :func:`png_bytes`, for embedding in JSON."""
    return base64.b64encode(png_bytes(gray)).decode("ascii")


def trajectory_images(positions: np.ndarray, forces: np.ndarray, timestamps: np.ndarray, centres: dict | None, size: int = IMAGE_SIZE) -> tuple[dict[str, np.ndarray], str]:
    """The three views of the active trajectory (both fingers merged) and the frame source used."""
    active, source = active_mask(forces, positions, centres)
    idx, pos, _ = combined_track(positions, forces, active)
    dt = _frame_dt(timestamps)[idx] if idx.size else None
    return {view: rasterise(pos, dt, view, size) for view in VIEW_BOUNDS}, source


# ---------------------------------------------------------------------------
# the full per-session analysis
# ---------------------------------------------------------------------------


def analyse(
    *,
    timestamps: np.ndarray,
    positions: np.ndarray,
    forces: np.ndarray,
    sites: list[dict],
    centres: dict[str, np.ndarray] | None,
    under: np.ndarray | None = None,
) -> dict:
    """Pattern analysis of one examination (matches ``schemas.PatternsResponse`` minus the id).

    ``positions`` ``[n, 2, 3]`` cleaned, ``forces`` ``[n, 2]`` glitch-clipped,
    ``sites`` from module B in time order (``t_start`` relative to the first
    frame), ``centres`` from :func:`analysis.breast_centres`, ``under``
    ``[n, 2]`` bool from :func:`analysis.under_mound_mask` (optional).
    """
    t = np.asarray(timestamps, dtype=float)
    t0 = float(t[0]) if t.size else 0.0
    dt = _frame_dt(t)
    active, source = active_mask(forces, positions, centres)
    idx, pos, f, pick = combined_track(positions, forces, active, return_pick=True)
    under_flags = np.asarray(under, dtype=bool)[idx, pick] if under is not None and idx.size else None
    labels, breast = region_of(pos[:, [0, 2]], centres, under_flags)
    notes = []
    if under_flags is not None and under_flags.any():
        notes.append("'under' regions are a geometric estimate of palpation beneath the lifted breast (inframammary fold); the model does not deform, so check against the video")
    if source == "motion":
        notes.append("the force channel shows almost no contact in this recording, so the pattern is computed from fingertip motion over the breast mounds instead of from presses")
    if centres is None:
        notes.append("no breast model: regions and radial/circular measures are not available (periphery only)")
    else:
        notes.append("regions are quadrants around each breast mound's centroid (nipple proxy, from the model), centre within 20 mm, periphery beyond 95 mm")
    notes.append("breast 'pos_z' is taken to be the patient's left (supine, head at the top of the top view); to be confirmed by the lab")
    notes.append("strip / circular / radial labels use provisional thresholds (docs/analysis.md)")

    rate = float(1.0 / np.median(dt)) if dt.size and np.median(dt) > 0 else 12.0
    overall = _describe(idx, pos, f, t, dt, labels, breast, centres, sites, t0, rate)
    eps = [_describe(idx[p], pos[p], f[p], t, dt, labels[p], breast[p], centres, sites, t0, rate) for p in episodes(idx, t, breast)]
    phs = [dict(name=name, **_describe(idx[p], pos[p], f[p], t, dt, labels[p], breast[p], centres, sites, t0, rate)) for name, p in zip(PHASE_NAMES, phases(idx))]
    for k, e in enumerate(eps, 1):
        e["index"] = k
    regions = [PERIPHERY] + [f"{b}:{k}" for b in BREAST_KEYS for k in REGION_KINDS]
    visits = clean_visits(collapse_runs(labels, t[idx] - t0, t[idx] - t0)) if idx.size else []
    per_breast = {}
    for b in BREAST_KEYS:
        m = breast == b
        if m.any():
            per_breast[b] = _describe(idx[m], pos[m], f[m], t, dt, labels[m], breast[m], centres, sites, t0, rate)
    return {
        "source": source,
        "n_active_frames": int(idx.size),
        "active_share": round(float(dt[idx].sum() / max(1e-9, dt.sum())), 4) if idx.size else 0.0,
        "overall": overall,
        "per_breast": per_breast,
        "episodes": eps,
        "phases": phs,
        "visits": [{**v, "t_start": round(v["t_start"], 2), "t_end": round(v["t_end"], 2)} for v in visits],
        "region_string": region_string(visits),
        "transitions": transition_matrix(visits, regions),
        "notes": notes,
        "references": {k: REFERENCES[k] for k in ("saslow2004", "krejtz2015", "fisher1993", "berens2009", "cristino2010", "datta2001")},
    }
