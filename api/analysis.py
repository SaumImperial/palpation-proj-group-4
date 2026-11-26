"""Module C: analysis. Provisional baseline for the per-session summary report and group statistics.

Inputs are module B outputs and session scalars only: glitch-clipped finger
forces, palpation sites, the finger positions and timestamps, plus the
breast model (vertices + region flags) and the lump list when available.
It never touches the pressure pad arrays. The owner of ``feature/analysis``
is expected to replace it; keep :func:`session_report`'s signature or update
``app/api/routes.py``.
"""

from __future__ import annotations

from typing import Iterable

import numpy as np

from .data.models import Lump
from .processing import PRESSURE_BANDS_N, pressure_band

PALPATED_RADIUS_MM = 12.0  # tissue within this distance of a press counts as palpated
LUMP_MARGIN_MM = 10.0  # finger within radius + margin of a lump centre counts as "near"
QUADRANTS = ("upper_outer", "upper_inner", "lower_outer", "lower_inner")
# Under-mound (inframammary fold) estimate, see under_mound_mask()
UNDER_FOOTPRINT_MM = 20.0  # fingertip within this of a mound vertex in the top view
UNDER_RIM_MARGIN_MM = 5.0  # fingertip no higher than this above the surrounding chest-wall ring
UNDER_INFERIOR_MM = 25.0  # and at least this far towards the feet from the mound centroid


def _frame_dt(timestamps: np.ndarray) -> np.ndarray:
    dt = np.diff(timestamps, append=timestamps[-1])
    if len(dt) > 1:
        dt[-1] = dt[-2]
    return dt


def time_per_pressure_band(forces: np.ndarray, timestamps: np.ndarray) -> list[dict]:
    """Seconds the examiner spent at each pressure level.

    Per frame the stronger of the two fingers decides the band, so time is
    not double counted when both fingers press.
    """
    dt = _frame_dt(timestamps)
    f = forces.max(axis=1)
    out = []
    for band, low, high in PRESSURE_BANDS_N:
        sel = (f >= low) & ((f < high) if high is not None else True)
        out.append({"band": band, "low": low, "high": high, "time_s": float(dt[sel].sum())})
    return out


def pressure_stats(forces: np.ndarray) -> tuple[float, float]:
    """Mean force over contact frames (any finger) and the peak force, in N."""
    f = forces.max(axis=1)
    contact = f >= PRESSURE_BANDS_N[0][1]
    mean = float(f[contact].mean()) if contact.any() else 0.0
    return mean, float(f.max()) if f.size else 0.0


def _force_stats(f: np.ndarray, dt: np.ndarray) -> dict:
    """Statistics of one force channel over its contact frames (force >= first band edge)."""
    contact = f >= PRESSURE_BANDS_N[0][1]
    fc = f[contact]
    if fc.size == 0:
        return {"mean": 0.0, "median": 0.0, "p90": 0.0, "max": float(f.max()) if f.size else 0.0, "std": 0.0, "contact_time_s": 0.0, "impulse_ns": 0.0}
    return {
        "mean": float(fc.mean()),
        "median": float(np.median(fc)),
        "p90": float(np.percentile(fc, 90)),
        "max": float(fc.max()),
        "std": float(fc.std(ddof=1)) if fc.size > 1 else 0.0,
        "contact_time_s": float(dt[contact].sum()),
        "impulse_ns": float((fc * dt[contact]).sum()),
    }


def pressure_summary(forces: np.ndarray, timestamps: np.ndarray) -> dict:
    """Force statistics overall (stronger finger per frame) and per finger.

    Every figure is over contact frames only, so idle time does not dilute the
    means. ``contact_share`` is contact time over session duration.
    """
    dt = _frame_dt(timestamps)
    duration = float(timestamps[-1] - timestamps[0]) or 1.0
    overall = _force_stats(forces.max(axis=1), dt)
    overall["contact_share"] = overall["contact_time_s"] / duration
    per_finger = {"left": _force_stats(forces[:, 0], dt), "right": _force_stats(forces[:, 1], dt)}
    for v in per_finger.values():
        v["contact_share"] = v["contact_time_s"] / duration
    return {"overall": overall, "per_finger": per_finger}


def contact_points(positions: np.ndarray, forces: np.ndarray) -> np.ndarray:
    """``[k, 3]`` positions of every frame/finger above contact force."""
    pts = []
    for finger in range(positions.shape[1]):
        m = forces[:, finger] >= PRESSURE_BANDS_N[0][1]
        pts.append(positions[m, finger, :])
    return np.concatenate(pts) if pts else np.zeros((0, 3))


def area_palpated_pct(points: np.ndarray, mesh_vertices: np.ndarray | None, breast_region: np.ndarray | None) -> tuple[float, str]:
    """Share of the breast surface palpated, and how it was measured.

    With the model: share of breast-mound vertices within ``PALPATED_RADIUS_MM``
    (top view) of a contact point and not far below it. Without it: area of
    the union of 12 mm discs around the contact points over the area of their
    convex hull, on a 4 mm grid.
    """
    if points.size == 0:
        return 0.0, "no contact"
    from scipy.spatial import cKDTree

    if mesh_vertices is not None and breast_region is not None and breast_region.any():
        reg = mesh_vertices[breast_region.astype(bool)]
        tree = cKDTree(points[:, [0, 2]])
        d, i = tree.query(reg[:, [0, 2]])
        hit = (d <= PALPATED_RADIUS_MM) & (reg[:, 1] >= points[i, 1] - 10.0)
        return float(100.0 * hit.mean()), "breast-mound vertices of the model within 12 mm of a press"
    xz = points[:, [0, 2]]
    if len(xz) < 3:
        return 0.0, "too few contact points"
    from scipy.spatial import ConvexHull, Delaunay

    hull = ConvexHull(xz)
    step = 4.0
    lo, hi = xz.min(axis=0), xz.max(axis=0)
    gx, gz = np.mgrid[lo[0] : hi[0] : step, lo[1] : hi[1] : step]
    grid = np.c_[gx.ravel(), gz.ravel()]
    inside = Delaunay(xz[hull.vertices]).find_simplex(grid) >= 0
    if not inside.any():
        return 0.0, "degenerate contact hull"
    d, _ = cKDTree(xz).query(grid[inside])
    return float(100.0 * (d <= PALPATED_RADIUS_MM).mean()), "12 mm discs around presses over the convex hull of all presses (no model)"


def breast_centres(mesh_vertices: np.ndarray | None, breast_region: np.ndarray | None) -> dict[str, np.ndarray] | None:
    """Centroid of each breast mound (keyed 'left'/'right' by the sign of z), a stand-in for the nipple."""
    if mesh_vertices is None or breast_region is None or not breast_region.any():
        return None
    reg = mesh_vertices[breast_region.astype(bool)]
    out = {}
    for name, sel in (("neg_z", reg[:, 2] < 0), ("pos_z", reg[:, 2] >= 0)):
        if sel.sum() >= 10:
            out[name] = reg[sel].mean(axis=0)
    return out or None


def under_mound_mask(
    positions: np.ndarray,
    forces: np.ndarray,
    mesh_vertices: np.ndarray | None,
    top_surface: np.ndarray | None,
    breast_region: np.ndarray | None,
    centres: dict[str, np.ndarray] | None = None,
) -> np.ndarray:
    """``[n_frames, n_fingers]`` bool: contact frames estimated to be *under* a breast mound.

    The model is a rigid, undeformed surface, so when the examiner lifts the
    breast and palpates the inframammary fold the tracked fingertip sits
    where the mound would be. Three geometric cues mark such frames: the
    fingertip is within the mound's footprint (``UNDER_FOOTPRINT_MM``), it is
    no higher than the surrounding chest-wall ring (the nearest top-surface
    vertex outside the mound, plus ``UNDER_RIM_MARGIN_MM``), and it lies on the
    inferior side of the mound centroid (``UNDER_INFERIOR_MM`` towards the
    feet). Pressing on top flattens the silicone by several centimetres, so the
    height cue alone would not do; the inferior cue keeps deep presses on the
    upper slope out. This is an estimate to be checked against the videos.
    """
    n, nf = forces.shape
    out = np.zeros((n, nf), dtype=bool)
    if mesh_vertices is None or top_surface is None or breast_region is None:
        return out
    top = np.asarray(top_surface, dtype=bool)
    reg = np.asarray(breast_region, dtype=bool)
    mound = mesh_vertices[top & reg]
    rim = mesh_vertices[top & ~reg]
    if len(mound) < 10 or len(rim) < 10:
        return out
    centres = centres or breast_centres(mesh_vertices, breast_region)
    if not centres:
        return out
    from scipy.spatial import cKDTree

    t_mound = cKDTree(mound[:, [0, 2]])
    t_rim = cKDTree(rim[:, [0, 2]])
    cs = np.stack(list(centres.values()))
    for finger in range(nf):
        m = forces[:, finger] >= PRESSURE_BANDS_N[0][1]
        if not m.any():
            continue
        P = positions[m, finger, :]
        d_mound, _ = t_mound.query(P[:, [0, 2]])
        _, i_rim = t_rim.query(P[:, [0, 2]])
        near = cs[np.linalg.norm(P[:, None, [0, 2]] - cs[None, :, [0, 2]], axis=2).argmin(axis=1)]
        out[m, finger] = (d_mound <= UNDER_FOOTPRINT_MM) & (P[:, 1] - rim[i_rim, 1] <= UNDER_RIM_MARGIN_MM) & (P[:, 0] - near[:, 0] >= UNDER_INFERIOR_MM)
    return out


def time_under_mound(positions: np.ndarray, under: np.ndarray, timestamps: np.ndarray, centres: dict[str, np.ndarray] | None) -> dict[str, float]:
    """Seconds with a fingertip under each mound (keys of ``centres``), any finger."""
    out = {k: 0.0 for k in (centres or {})}
    if not centres or not under.any():
        return out
    dt = _frame_dt(timestamps)
    cs = np.stack(list(centres.values()))
    keys = list(centres.keys())
    any_under = under.any(axis=1)
    finger = under.argmax(axis=1)
    P = positions[np.arange(len(positions)), finger, :][any_under]
    near = np.linalg.norm(P[:, None, [0, 2]] - cs[None, :, [0, 2]], axis=2).argmin(axis=1)
    for k, w in zip(near, dt[any_under]):
        out[keys[k]] += float(w)
    return out


def time_per_quadrant(positions: np.ndarray, forces: np.ndarray, timestamps: np.ndarray, centres: dict[str, np.ndarray] | None) -> tuple[dict[str, float], str]:
    """Seconds of contact in each quadrant, both breasts combined.

    Each contact frame is assigned to the nearer breast centre; "upper" is
    towards the head (smaller x), "outer" is away from the midline (larger |z|
    than the centre). Without centres every quadrant is 0.
    """
    out = {q: 0.0 for q in QUADRANTS}
    if centres is None:
        return out, "quadrants need nipple positions (none yet)"
    dt = _frame_dt(timestamps)
    cs = np.stack(list(centres.values()))
    for finger in range(positions.shape[1]):
        m = forces[:, finger] >= PRESSURE_BANDS_N[0][1]
        if not m.any():
            continue
        P = positions[m, finger, :]
        d = np.linalg.norm(P[:, None, [0, 2]] - cs[None, :, [0, 2]], axis=2)
        c = cs[d.argmin(axis=1)]
        upper = P[:, 0] < c[:, 0]
        outer = np.abs(P[:, 2]) > np.abs(c[:, 2])
        w = dt[m]
        out["upper_outer"] += float(w[upper & outer].sum())
        out["upper_inner"] += float(w[upper & ~outer].sum())
        out["lower_outer"] += float(w[~upper & outer].sum())
        out["lower_inner"] += float(w[~upper & ~outer].sum())
    return out, "quadrants split at the centroid of each breast mound of the model (nipple proxy)"


def lump_contacts(positions: np.ndarray, forces: np.ndarray, timestamps: np.ndarray, lumps: Iterable[Lump]) -> list[dict]:
    """Time with a pressing finger near each lump and the time of first such contact."""
    dt = _frame_dt(timestamps)
    t0 = timestamps[0]
    out = []
    for lump in lumps:
        c = np.asarray(lump.position)
        r = lump.radius + LUMP_MARGIN_MM
        near_any = np.zeros(len(timestamps), dtype=bool)
        for finger in range(positions.shape[1]):
            d = np.linalg.norm(positions[:, finger, :] - c, axis=1)
            near_any |= (d <= r) & (forces[:, finger] >= PRESSURE_BANDS_N[0][1])
        first = float(timestamps[near_any][0] - t0) if near_any.any() else None
        out.append({"lump_id": lump.id, "time_near_lump_s": float(dt[near_any].sum()), "time_to_first_contact_s": first})
    return out


def session_report(
    session_id: str,
    *,
    timestamps: np.ndarray,
    positions: np.ndarray,
    forces: np.ndarray,
    mesh_vertices: np.ndarray | None = None,
    breast_region: np.ndarray | None = None,
    lumps: Iterable[Lump] = (),
    top_surface: np.ndarray | None = None,
) -> dict:
    """Assemble the per-session summary (matches ``schemas.SummaryReport``)."""
    pts = contact_points(positions, forces)
    centres = breast_centres(mesh_vertices, breast_region)
    under = under_mound_mask(positions, forces, mesh_vertices, top_surface, breast_region, centres)
    under_s = time_under_mound(positions, under, timestamps, centres)
    area, area_method = area_palpated_pct(pts, mesh_vertices, breast_region)
    mean_p, peak_p = pressure_stats(forces)
    pressure = pressure_summary(forces, timestamps)
    quad, quad_method = time_per_quadrant(positions, forces, timestamps, centres)
    lumps = list(lumps)
    notes = [
        f"area palpated: {area_method}",
        quad_method,
        "pressure bands are provisional edges (module B)",
    ]
    if not lumps:
        notes.append("no lump positions (data/lumps.csv) yet, so lump contacts are empty")
    if top_surface is not None and centres:
        notes.append("time under the breast is a geometric estimate (fingertip inside the mound footprint, at chest-wall height, on the inferior side); the model does not deform, so check it against the video")
    return {
        "session_id": session_id,
        "duration_s": float(timestamps[-1] - timestamps[0]),
        "area_palpated_pct": round(area, 1),
        "mean_pressure": round(mean_p, 3),
        "peak_pressure": round(peak_p, 3),
        "pressure_units": "N",
        "time_per_pressure_band": [{**b, "time_s": round(b["time_s"], 2)} for b in time_per_pressure_band(forces, timestamps)],
        "time_per_quadrant_s": {k: round(v, 2) for k, v in quad.items()},
        "time_under_mound_s": {k: round(v, 2) for k, v in under_s.items()},
        "lump_contacts": lump_contacts(positions, forces, timestamps, lumps),
        "pressure": {k: ({kk: round(vv, 3) for kk, vv in v.items()} if k == "overall" else {fk: {kk: round(vv, 3) for kk, vv in fv.items()} for fk, fv in v.items()}) for k, v in pressure.items()},
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Feature table and group statistics
# ---------------------------------------------------------------------------

FEATURE_NAMES: tuple[str, ...] = (
    "duration_s",
    "area_palpated_pct",
    "mean_pressure",
    "median_pressure",
    "p90_pressure",
    "peak_pressure",
    "std_pressure",
    "contact_share",
    "impulse_ns",
    "left_mean_pressure",
    "right_mean_pressure",
    "light_frac",
    "medium_frac",
    "deep_frac",
    "n_sites",
    "sites_per_min",
    "mean_dwell_s",
    "upper_outer_s",
    "upper_inner_s",
    "lower_outer_s",
    "lower_inner_s",
    "under_mound_s",
)

GROUP_KEYS: tuple[str, ...] = ("role", "experience_level", "has_pressure_pad")


def session_features(report: dict, sites: dict, meta: dict) -> dict:
    """One flat feature row per session from its report, sites summary and metadata."""
    bands = {b["band"]: b["time_s"] for b in report["time_per_pressure_band"]}
    contact = sum(bands.values()) or 1.0
    q = report["time_per_quadrant_s"]
    return {
        "session_id": report["session_id"],
        "participant_id": meta.get("participant_id", ""),
        "role": meta.get("role", "unknown") or "unknown",
        "experience_level": meta.get("experience_level", "unknown") or "unknown",
        "has_pressure_pad": bool(meta.get("has_pressure_pad", False)),
        "duration_s": round(float(report["duration_s"]), 2),
        "area_palpated_pct": round(float(report["area_palpated_pct"]), 1),
        "mean_pressure": round(float(report["mean_pressure"]), 3),
        "median_pressure": round(float(report.get("pressure", {}).get("overall", {}).get("median", 0.0)), 3),
        "p90_pressure": round(float(report.get("pressure", {}).get("overall", {}).get("p90", 0.0)), 3),
        "peak_pressure": round(float(report["peak_pressure"]), 3),
        "std_pressure": round(float(report.get("pressure", {}).get("overall", {}).get("std", 0.0)), 3),
        "contact_share": round(float(report.get("pressure", {}).get("overall", {}).get("contact_share", 0.0)), 3),
        "impulse_ns": round(float(report.get("pressure", {}).get("overall", {}).get("impulse_ns", 0.0)), 2),
        "left_mean_pressure": round(float(report.get("pressure", {}).get("per_finger", {}).get("left", {}).get("mean", 0.0)), 3),
        "right_mean_pressure": round(float(report.get("pressure", {}).get("per_finger", {}).get("right", {}).get("mean", 0.0)), 3),
        "light_frac": round(bands.get("light", 0.0) / contact, 3),
        "medium_frac": round(bands.get("medium", 0.0) / contact, 3),
        "deep_frac": round(bands.get("deep", 0.0) / contact, 3),
        "n_sites": int(sites.get("n_sites", 0)),
        "sites_per_min": round(float(sites.get("sites_per_min", 0.0)), 2),
        "mean_dwell_s": round(float(sites.get("mean_dwell_s", 0.0)), 3),
        "upper_outer_s": round(float(q.get("upper_outer", 0.0)), 2),
        "upper_inner_s": round(float(q.get("upper_inner", 0.0)), 2),
        "lower_outer_s": round(float(q.get("lower_outer", 0.0)), 2),
        "lower_inner_s": round(float(q.get("lower_inner", 0.0)), 2),
        "under_mound_s": round(float(sum(report.get("time_under_mound_s", {}).values())), 2),
    }


def group_stats(features: list[dict], by: str) -> list[dict]:
    """Mean and sample standard deviation of every feature per group value."""
    if by not in GROUP_KEYS:
        raise ValueError(f"group by must be one of {GROUP_KEYS}")
    groups: dict[str, list[dict]] = {}
    for f in features:
        key = f[by]
        key = ("pad" if key else "no pad") if by == "has_pressure_pad" else str(key)
        groups.setdefault(key, []).append(f)
    out = []
    for name in sorted(groups):
        rows = groups[name]
        means, sds = {}, {}
        for feat in FEATURE_NAMES:
            vals = np.asarray([r[feat] for r in rows], dtype=float)
            means[feat] = round(float(vals.mean()), 3)
            sds[feat] = round(float(vals.std(ddof=1)), 3) if len(vals) > 1 else 0.0
        out.append({"group": name, "n": len(rows), "session_ids": [r["session_id"] for r in rows], "means": means, "sds": sds})
    return out
