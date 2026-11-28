"""Module C (analysis): the search pattern of one examination, ported from Carla's prototype.

Works on module B output only (the cleaned samples and presses of processing.py) plus the breast
circles of the geometry. Each part of the examination is described with published measures; the
methods and references are in docs/analysis.md.

- Regions (Saslow et al. 2004): every contact moment is in the centre or one of the four quadrants
  of the nearer breast, or in the periphery, giving a region sequence like an eye-tracking scanpath.
- Sequence by area: that sequence as a first-order Markov transition table with Krejtz et al.'s
  (2015) transition and stationary entropies, revisits and the order of first visits.
- Direction of travel (circular statistics, Fisher 1993; Berens 2009): a 16-direction rose, the
  circular mean, the axial resultant length, and how much of the motion goes round the breast centre
  or towards and away from it. From these a provisional strip / circular / radial / mixed label.
- Segments: episodes split at lifts of the hand longer than PATTERN_PAUSE_S or a change of breast,
  and three equal thirds of contact (early / middle / late), each with the same statistics.
- Trajectory images: the contact path drawn in three views at one fixed scale (Ding 2023), the
  input of the motion-motif and similarity analysis.

Coordinates are the tracker's (lab readme): x runs head to feet, y up, z across the body. In the
top view z is drawn to the right and x downwards, so a heading of 0 deg is towards +z and 90 deg is
towards the feet.
"""

from __future__ import annotations

import base64
import struct
import zlib

import numpy as np
import pandas as pd

from .. import config
from ..data.models import Geometry
from ..processing import Processed

KINDS = ("centre",) + config.QUADRANTS + ("under",)     # "under" = beneath the lifted breast (step 5)
PERIPHERY = "periphery"
PHASE_NAMES = ("early", "middle", "late")
N_HEADING_BINS = 16
SHORT_KIND = {"centre": "C", "upper_outer": "UO", "upper_inner": "UI", "lower_outer": "LO",
              "lower_inner": "LI", "under": "U"}

# one fixed scale for every examination, in mm: (horizontal axis, from, to), (vertical axis, from, to)
VIEW_BOUNDS = {
    "top": (("z", -240.0, 240.0), ("x", -190.0, 230.0)),     # head at the top
    "front": (("z", -240.0, 240.0), ("y", 220.0, 0.0)),      # looking from the feet
    "side": (("x", -190.0, 230.0), ("y", 220.0, 0.0)),       # looking from the patient's side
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
# the track: which moments count, and where the leading finger was
# ---------------------------------------------------------------------------

def finger_arrays(samples: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Positions [n, 2 fingers, xyz] and forces [n, 2] from the cleaned samples."""
    pos = np.stack([samples[[f"x{h}", f"y{h}", f"z{h}"]].to_numpy(float) for h in (1, 2)], axis=1)
    force = samples[["f1", "f2"]].to_numpy(float)
    return pos, force


def active_mask(samples: pd.DataFrame, geometry: Geometry) -> tuple[np.ndarray, str]:
    """[n, 2] moments each finger counts, and the source: "contact" normally; "motion" when the force
    sensor shows almost no contact (then a finger moving over a breast counts instead, so the
    examination still gets a pattern, flagged as such)."""
    contact = samples[["contact1", "contact2"]].to_numpy(bool)
    if contact.sum() >= config.PATTERN_MIN_CONTACT_ROWS:
        return contact, "contact"
    pos, _ = finger_arrays(samples)
    out = np.zeros_like(contact)
    for f in range(2):
        x, z = pos[:, f, 0], pos[:, f, 2]
        over = np.zeros(len(x), bool)
        for b in geometry.breasts.values():
            over |= b.contains(x, z, config.BREAST_MARGIN)
        speed = np.hypot(np.diff(x, prepend=x[:1]), np.diff(z, prepend=z[:1]))
        out[:, f] = over & (speed > 0.5)
    return out, "motion"


def leading_track(samples: pd.DataFrame, active: np.ndarray):
    """Row numbers of the active moments, which finger leads at each (the harder-pressing one when both
    are active), and that finger's position [k, 3] and force [k]: the two hands merged into one path."""
    pos, force = finger_arrays(samples)
    idx = np.flatnonzero(active.any(axis=1))
    a = active[idx]
    pick = np.where(a[:, 0] & ~a[:, 1], 0, np.where(a[:, 1] & ~a[:, 0], 1, force[idx].argmax(axis=1)))
    return idx, pick, pos[idx, pick], force[idx, pick]


# ---------------------------------------------------------------------------
# regions and the sequence by area
# ---------------------------------------------------------------------------

def regions_of(x: np.ndarray, z: np.ndarray, geometry: Geometry, under: np.ndarray | None = None):
    """Region label ("negZ:upper_outer", ..., or "periphery") and nearer breast for each top-view point.
    Quadrants are the app's own (Breast.quadrant_of); the centre is within PATTERN_CENTRE_MM. The nearer
    breast is given for periphery points too, so the episodes and the per-breast parts follow the hand
    across the gap between the breasts (a lift is told apart by time, not by position)."""
    n = len(x)
    keys = list(geometry.breasts)
    if not keys or n == 0:
        return np.full(n, PERIPHERY, object), np.full(n, "", object)
    dist = np.stack([np.hypot(x - b.centre_x, z - b.centre_z) for b in geometry.breasts.values()], axis=1)
    nearest = dist.argmin(axis=1)
    d = dist[np.arange(n), nearest]
    kind = np.empty(n, object)
    for i, key in enumerate(keys):
        m = nearest == i
        kind[m] = geometry.breasts[key].quadrant_of(x[m], z[m])
    kind[d <= config.PATTERN_CENTRE_MM] = "centre"
    if under is not None:
        kind[np.asarray(under, bool)] = "under"
    breast = np.array(keys, object)[nearest]
    radius = np.array([geometry.breasts[k].radius for k in keys])[nearest] * config.BREAST_MARGIN
    labels = np.array([f"{b}:{k}" for b, k in zip(breast, kind)], object)
    off = (d > radius) & (kind != "under")
    labels[off] = PERIPHERY
    return labels, breast


def visits_of(labels, t: np.ndarray, dt: np.ndarray) -> list[dict]:
    """Consecutive equal labels merged into visits; flickers (shorter than 0.25 s and under 3 rows) dropped."""
    raw: list[dict] = []
    for lab, a, w in zip(labels, t, dt):
        if raw and raw[-1]["region"] == lab:
            raw[-1]["tEnd"], raw[-1]["n"] = float(a + w), raw[-1]["n"] + 1
        else:
            raw.append({"region": str(lab), "tStart": float(a), "tEnd": float(a + w), "n": 1})
    kept = [v for v in raw if v["tEnd"] - v["tStart"] >= 0.25 or v["n"] >= 3] or raw
    out: list[dict] = []
    for v in kept:
        if out and out[-1]["region"] == v["region"]:
            out[-1]["tEnd"], out[-1]["n"] = v["tEnd"], out[-1]["n"] + v["n"]
        else:
            out.append(dict(v))
    return out


def transitions(visits: list[dict], regions: list[str]) -> dict:
    """First-order Markov transitions between consecutive visits and Krejtz et al.'s (2015) entropies.
    counts[i][j] = moves from regions[i] to regions[j]. Transition entropy is the visit-weighted mean of
    the row entropies, stationary entropy that of the visit shares; both in bits and normalised by
    log2(number of regions) so examinations compare."""
    index = {r: i for i, r in enumerate(regions)}
    k = len(regions)
    seq = [index[v["region"]] for v in visits if v["region"] in index]
    counts = np.zeros((k, k), int)
    for a, b in zip(seq[:-1], seq[1:]):
        counts[a, b] += 1
    rows = counts.sum(axis=1, keepdims=True)
    probs = np.divide(counts, rows, out=np.zeros((k, k)), where=rows > 0)
    visited = np.bincount(seq, minlength=k).astype(float)
    pi = visited / visited.sum() if visited.sum() else np.zeros(k)
    logp = np.log2(np.where(probs > 0, probs, 1.0))
    h_t = float((pi * -(probs * logp).sum(axis=1)).sum())
    h_s = float(-(pi[pi > 0] * np.log2(pi[pi > 0])).sum())
    norm = float(np.log2(k)) if k > 1 else 1.0
    return {"regions": regions, "counts": counts.tolist(), "probabilities": np.round(probs, 4).tolist(),
            "nTransitions": int(counts.sum()),
            "transitionEntropy": round(h_t, 4), "stationaryEntropy": round(h_s, 4),
            "transitionEntropyNorm": round(h_t / norm, 4), "stationaryEntropyNorm": round(h_s / norm, 4)}


def short_name(region: str) -> str:
    """"negZ:upper_outer" -> "RUO" (R/L from the breast's label), periphery -> "P"."""
    if region == PERIPHERY:
        return "P"
    key, kind = region.split(":")
    side = config.BREAST_LABELS.get(key, key)[:1]
    return side + SHORT_KIND.get(kind, "?")


def sequence(visits: list[dict], dwell: dict[str, float]) -> dict:
    """Order of first visits, revisits and time per region."""
    order: list[str] = []
    revisits = 0
    for v in visits:
        if v["region"] in order:
            revisits += 1
        else:
            order.append(v["region"])
    return {"nVisits": len(visits), "nRegions": len(order), "firstVisitOrder": order, "revisits": revisits,
            "dwell": {k: round(float(s), 2) for k, s in sorted(dwell.items())},
            "string": " > ".join(short_name(v["region"]) for v in visits)}


def region_string(visits: list[dict], keys) -> str:
    """One letter per visit, for string-edit comparison of two examinations (Cristino et al. 2010)."""
    alphabet = {PERIPHERY: "p"}
    for i, b in enumerate(keys):
        for j, kind in enumerate(KINDS):
            alphabet[f"{b}:{kind}"] = chr(ord("A") + i * len(KINDS) + j)
    return "".join(alphabet.get(v["region"], "?") for v in visits)


def levenshtein(a: str, b: str) -> int:
    """Edit distance between two region strings."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# ---------------------------------------------------------------------------
# direction of travel
# ---------------------------------------------------------------------------

def resample_by_length(points: np.ndarray, step: float = config.PATTERN_STEP_MM) -> np.ndarray:
    """Points [k, 2] every `step` mm along the path, so a long stay at one spot does not outweigh a stroke."""
    if len(points) < 2:
        return points
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
    if s[-1] < step:
        return points[[0, -1]]
    grid = np.arange(0.0, s[-1], step)
    return np.stack([np.interp(grid, s, points[:, 0]), np.interp(grid, s, points[:, 1])], axis=1)


def smooth(points: np.ndarray, n: int) -> np.ndarray:
    """Centred moving average over n rows, which removes the small circles made at each spot."""
    n = min(int(n), len(points) // 4)
    if n <= 1:
        return points
    k = np.ones(n) / n
    return np.stack([np.convolve(points[:, i], k, mode="valid") for i in range(points.shape[1])], axis=1)


def _empty_heading() -> dict:
    return {"nSteps": 0, "pathLength": 0.0,
            "binEdges": np.linspace(-180.0, 180.0, N_HEADING_BINS + 1).tolist(),
            "rose": [0.0] * N_HEADING_BINS, "meanDirection": 0.0, "resultantLength": 0.0,
            "meanAxis": 0.0, "axialResultantLength": 0.0, "headFeetShare": 0.0, "acrossShare": 0.0,
            "reversals": 0, "reversalsPer100mm": 0.0, "tortuosity": 1.0}


def headings(xz: np.ndarray, centre: np.ndarray | None) -> dict:
    """Circular statistics of the direction of travel on the smoothed, evenly resampled top-view path.

    Heading = atan2(dx, dz) in degrees. Returns the rose (share of path per direction), the circular
    mean and resultant length (Fisher 1993, 2.3.1), the axial resultant length and mean axis (angles
    doubled, Fisher 1993, 2.3.4), reversals along that axis, tortuosity (raw over smoothed length:
    how much small circling there was) and, given the breast centre, the radial and tangential shares
    of the motion and which way it turns (anticlockwise as drawn = positive)."""
    raw_len = float(np.linalg.norm(np.diff(xz, axis=0), axis=1).sum()) if len(xz) > 1 else 0.0
    pts = resample_by_length(smooth(xz, round(config.PATTERN_SMOOTH_S * config.SAMPLE_RATE_HZ)))
    if len(pts) < 3:
        return _empty_heading()
    d = np.diff(pts, axis=0)
    ang = np.arctan2(d[:, 0], d[:, 1])
    length = float(np.linalg.norm(d, axis=1).sum())
    rose, edges = np.histogram(np.degrees(ang), bins=N_HEADING_BINS, range=(-180.0, 180.0))
    c, s = np.cos(ang).mean(), np.sin(ang).mean()
    c2, s2 = np.cos(2 * ang).mean(), np.sin(2 * ang).mean()
    mean_axis = float(np.degrees(np.arctan2(s2, c2)) / 2.0)
    along_x = np.abs(np.sin(ang))
    axis = np.array([np.sin(np.radians(mean_axis)), np.cos(np.radians(mean_axis))])
    sign = np.sign(d @ axis)
    sign = sign[sign != 0]
    reversals = int((np.diff(sign) != 0).sum()) if sign.size > 1 else 0
    out = {"nSteps": int(len(ang)), "pathLength": round(length, 1), "binEdges": edges.tolist(),
           "rose": np.round(rose / max(1, rose.sum()), 4).tolist(),
           "meanDirection": round(float(np.degrees(np.arctan2(s, c))), 1),
           "resultantLength": round(float(np.hypot(c, s)), 4),
           "meanAxis": round(mean_axis, 1), "axialResultantLength": round(float(np.hypot(c2, s2)), 4),
           "headFeetShare": round(float((along_x > np.cos(np.radians(30))).mean()), 4),
           "acrossShare": round(float((along_x < np.sin(np.radians(30))).mean()), 4),
           "reversals": reversals, "reversalsPer100mm": round(100.0 * reversals / max(length, 1e-9), 3),
           "tortuosity": round(raw_len / max(length, 1e-9), 3)}
    if centre is not None:
        mid = (pts[:-1] + pts[1:]) / 2.0 - centre
        r = np.linalg.norm(mid, axis=1)
        v_len = np.linalg.norm(d, axis=1)
        ok = (r > 1e-6) & (v_len > 1e-9)
        if ok.sum() >= 3:
            u, v, vn = mid[ok] / r[ok, None], d[ok], v_len[ok]
            radial = np.abs((u * v).sum(axis=1) / vn)
            cross = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
            sense = float(np.sign(cross).mean())
            out.update({"radialShare": round(float(radial.mean()), 4),
                        "tangentialShare": round(float(np.abs(cross / vn).mean()), 4),
                        "rotationConsistency": round(abs(sense), 4),
                        "rotationSense": "anticlockwise" if sense > 0.15 else "clockwise" if sense < -0.15 else "mixed",
                        "meanRadius": round(float(r[ok].mean()), 1)})
    return out


def pattern_label(h: dict) -> dict:
    """Strip / circular / radial scores in [0, 1] and a provisional label (thresholds in config.py):
    strip = one dominant axis of motion, more so with frequent reversals along it (lawn-mower strokes);
    circular = more round the centre than towards it, times how consistently it turns;
    radial = more towards and away from the centre than round it (spokes, the wedge pattern)."""
    if h["nSteps"] < 6:
        return {"strip": 0.0, "circular": 0.0, "radial": 0.0, "label": "too short", "confidence": 0.0}
    tangential, radial_share = h.get("tangentialShare", 0.0), h.get("radialShare", 0.0)
    scores = {"strip": h["axialResultantLength"] * min(1.0, 0.5 + h["reversalsPer100mm"]),
              "circular": max(0.0, tangential - radial_share) * h.get("rotationConsistency", 0.0),
              "radial": max(0.0, radial_share - tangential)}
    best = max(scores, key=scores.get)
    label = best if scores[best] >= config.PATTERN_MIN_SCORE[best] else "mixed"
    ranked = sorted(scores.values(), reverse=True)
    return {**{k: round(v, 4) for k, v in scores.items()}, "label": label,
            "confidence": round(ranked[0] - ranked[1], 4) if label != "mixed" else 0.0}


# ---------------------------------------------------------------------------
# parts of the examination
# ---------------------------------------------------------------------------

def episodes(t: np.ndarray, breast: np.ndarray) -> list[np.ndarray]:
    """Positions (into the active track) of each episode: split at lifts longer than PATTERN_PAUSE_S and at
    a change of the nearer breast that lasts (over 80% of the next 2 s); parts shorter than
    PATTERN_MIN_EPISODE_S join their neighbour."""
    n = len(t)
    if n == 0:
        return []
    hold = round(2 * config.SAMPLE_RATE_HZ)
    cuts = [0]
    for k in range(1, n):
        if t[k] - t[k - 1] > config.PATTERN_PAUSE_S:
            cuts.append(k)
        elif breast[k] and breast[k - 1] and breast[k] != breast[k - 1]:
            ahead = breast[k:k + hold]
            if len(ahead) >= hold // 2 and (ahead == breast[k]).mean() > 0.8:
                cuts.append(k)
    cuts.append(n)
    merged: list[np.ndarray] = []
    carry = None
    for a, b in zip(cuts[:-1], cuts[1:]):
        part = np.arange(a, b) if carry is None else np.concatenate([carry, np.arange(a, b)])
        carry = None
        if t[part[-1]] - t[part[0]] >= config.PATTERN_MIN_EPISODE_S:
            merged.append(part)
        elif merged:
            merged[-1] = np.concatenate([merged[-1], part])
        else:
            carry = part
    if carry is not None:
        merged.append(carry)
    return merged


def describe(part: np.ndarray, track: dict, geometry: Geometry, presses) -> dict:
    """The statistics of one part of the examination (positions into the active track)."""
    if part.size == 0:
        return {}
    t, dt, xz = track["t"][part], track["dt"][part], track["xz"][part]
    labels, breast, force = track["labels"][part], track["breast"][part], track["force"][part]
    on = [b for b in breast if b]
    main = max(set(on), key=on.count) if on else None
    centre = None
    if main in geometry.breasts:
        b = geometry.breasts[main]
        centre = np.array([b.centre_x, b.centre_z])
    h = headings(xz, centre)
    dwell: dict[str, float] = {}
    for lab, w in zip(labels, dt):
        dwell[lab] = dwell.get(lab, 0.0) + float(w)
    active = float(dt.sum())
    touching = force[force > config.CONTACT_FORCE]
    t0, t1 = float(t[0]), float(t[-1] + dt[-1])
    return {"tStart": round(t0, 2), "tEnd": round(t1, 2), "activeTime": round(active, 2),
            "breast": main, "breastShare": round(on.count(main) / len(breast), 3) if main else 0.0,
            "nPresses": sum(1 for p in presses if t0 - 1e-6 <= p.t_start <= t1 + 1e-6),
            "meanForce": round(float(touching.mean()), 3) if touching.size else 0.0,
            "peakForce": round(float(force.max()), 3),
            "pathLength": h["pathLength"], "speed": round(h["pathLength"] / active, 1) if active > 0 else 0.0,
            "heading": h, "pattern": pattern_label(h), "sequence": sequence(visits_of(labels, t, dt), dwell)}


def analyse(proc: Processed, geometry: Geometry, under: np.ndarray | None = None) -> dict:
    """The full search-pattern analysis of one examination. `under` ([n rows, 2 fingers] bool) marks
    moments estimated to be beneath the lifted breast (step 5); without it there is no "under" region."""
    samples = proc.samples
    active, source = active_mask(samples, geometry)
    idx, pick, pos, force = leading_track(samples, active)
    under_k = np.asarray(under, bool)[idx, pick] if under is not None and idx.size else None
    labels, breast = regions_of(pos[:, 0], pos[:, 2], geometry, under_k)
    t_all, dt_all = samples["t"].to_numpy(float), samples["dt"].to_numpy(float)
    track = {"t": t_all[idx], "dt": dt_all[idx], "xz": pos[:, [0, 2]], "labels": labels,
             "breast": breast, "force": force}
    keys = list(geometry.breasts)
    every = np.arange(idx.size)

    notes = []
    if source == "motion":
        notes.append("The force sensor shows almost no contact in this recording, so the pattern is worked out "
                     "from finger movement over the breasts instead of from presses.")
    if under_k is not None and under_k.any():
        notes.append("'Under' is an estimate of examining beneath the lifted breast; the model does not "
                     "bend, so check it against the video.")
    notes.append(f"Regions are the quadrants of each breast circle, the centre within {config.PATTERN_CENTRE_MM:g} mm "
                 "of its middle; anything outside the circles is the periphery.")
    notes.append("Strip, circular and radial labels use provisional thresholds (see Estimated values).")

    visits = visits_of(labels, track["t"], track["dt"])
    regions = [PERIPHERY] + [f"{b}:{k}" for b in keys for k in KINDS]
    parts = episodes(track["t"], breast)
    thirds = [p for p in np.array_split(every, 3) if p.size] if idx.size else []
    eps = [describe(p, track, geometry, proc.presses) for p in parts]
    for k, e in enumerate(eps, 1):
        e["index"] = k
    return {
        "source": source,
        "activeShare": round(float(track["dt"].sum() / max(dt_all.sum(), 1e-9)), 4),
        "overall": describe(every, track, geometry, proc.presses),
        "perBreast": {b: describe(every[breast == b], track, geometry, proc.presses)
                      for b in keys if (breast == b).any()},
        "episodes": eps,
        "phases": [{"name": name, **describe(p, track, geometry, proc.presses)} for name, p in zip(PHASE_NAMES, thirds)],
        "visits": [{**v, "tStart": round(v["tStart"], 2), "tEnd": round(v["tEnd"], 2)} for v in visits],
        "regionString": region_string(visits, keys),
        "transitions": transitions(visits, regions),
        "regionNames": {r: short_name(r) for r in regions},
        "notes": notes,
        "references": {k: REFERENCES[k] for k in ("saslow2004", "krejtz2015", "fisher1993", "berens2009",
                                                  "cristino2010", "datta2001")},
    }


# ---------------------------------------------------------------------------
# trajectory images
# ---------------------------------------------------------------------------

def densify(u: np.ndarray, v: np.ndarray, w: np.ndarray | None = None):
    """Points along the straight lines between consecutive image points, about one per pixel, so a
    drawn path has no gaps; each segment's weight is shared among its points."""
    if len(u) < 2:
        return u, v, w
    steps = np.maximum(1, np.ceil(np.hypot(np.diff(u), np.diff(v))).astype(int))
    seg = np.repeat(np.arange(len(steps)), steps)
    frac = np.arange(steps.sum()) - np.repeat(np.cumsum(steps) - steps, steps)
    frac = frac / steps[seg]
    uu = u[seg] + (u[seg + 1] - u[seg]) * frac
    vv = v[seg] + (v[seg + 1] - v[seg]) * frac
    return uu, vv, (None if w is None else (w[:-1] / steps)[seg])


def rasterise(points: np.ndarray, weights: np.ndarray, view: str, size: int = IMAGE_SIZE) -> np.ndarray:
    """Time-weighted line drawing of a path [k, 3] in one view, [size, size] in 0..1 (log brightness)."""
    (ax0, lo0, hi0), (ax1, lo1, hi1) = VIEW_BOUNDS[view]
    col = {"x": 0, "y": 1, "z": 2}
    img = np.zeros((size, size))
    if len(points) == 0:
        return img
    u = (points[:, col[ax0]] - lo0) / (hi0 - lo0) * (size - 1)
    v = (points[:, col[ax1]] - lo1) / (hi1 - lo1) * (size - 1)
    u, v, w = densify(u, v, np.asarray(weights, float))
    ui = np.clip(np.round(u).astype(int), 0, size - 1)
    vi = np.clip(np.round(v).astype(int), 0, size - 1)
    np.add.at(img, (vi, ui), w)
    if img.max() > 0:
        img = np.log1p(img / img[img > 0].mean())
        img /= img.max()
    return img


def trajectory_images(proc: Processed, geometry: Geometry, size: int = IMAGE_SIZE) -> tuple[dict, str]:
    """The three views of the active path (both fingers merged), and the source of the moments used."""
    active, source = active_mask(proc.samples, geometry)
    idx, _, pos, _ = leading_track(proc.samples, active)
    dt = proc.samples["dt"].to_numpy(float)[idx]
    return {view: rasterise(pos, dt, view, size) for view in VIEW_BOUNDS}, source


def png_b64(gray: np.ndarray) -> str:
    """A [h, w] array in 0..1 as a base64 greyscale PNG (no image library needed)."""
    arr = np.round(np.clip(gray, 0, 1) * 255).astype(np.uint8)
    h, w = arr.shape
    raw = b"".join(b"\x00" + arr[r].tobytes() for r in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    return base64.b64encode(png).decode("ascii")
