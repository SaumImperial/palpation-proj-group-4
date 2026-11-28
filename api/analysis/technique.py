"""Module C (analysis): How the examination was done: search efficiency, revisits, pressure per quadrant and a checklist."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .. import config
from ..data.models import Geometry
from ..processing import HANDS, Processed


def path_length(samples) -> float:
    """Millimetres travelled by both fingers while touching. Big jumps are tracker glitches, not travel."""
    total = 0.0
    for h in HANDS:
        on = samples[f"contact{h}"].to_numpy()
        x, z = samples[f"x{h}"].to_numpy(), samples[f"z{h}"].to_numpy()
        step = np.hypot(np.diff(x), np.diff(z))
        both = on[1:] & on[:-1]
        total += float(step[both & (step < config.MAX_STEP_MM)].sum())
    return total


def coverage_curve(first_touch: np.ndarray, mask: np.ndarray, start: float, end: float,
                   points: int = 120) -> tuple[np.ndarray, np.ndarray]:
    """Percent of the breast area touched so far, sampled at even times."""
    times = np.linspace(start, max(end, start + 1e-6), points)
    first = np.sort(first_touch[mask & np.isfinite(first_touch)])
    n = int(mask.sum())
    pct = 100.0 * np.searchsorted(first, times, side="right") / n if n else np.zeros(points)
    return times, pct


def time_to_reach(first_touch: np.ndarray, mask: np.ndarray, share: float) -> float:
    """Seconds until this share of the finally-covered area was touched."""
    first = np.sort(first_touch[mask & np.isfinite(first_touch)])
    if not len(first):
        return np.nan
    return float(first[int(np.ceil(share * len(first))) - 1])


def revisit_pct(samples, first_touch: np.ndarray, grid) -> float:
    """Share of contact time spent on spots first touched more than REVISIT_AFTER_S earlier."""
    on = samples["contact"].to_numpy()
    if not on.any():
        return 0.0
    ix = np.floor((samples["ax"].to_numpy()[on] - grid.x0) / grid.cell).astype(int)
    iz = np.floor((samples["az"].to_numpy()[on] - grid.z0) / grid.cell).astype(int)
    ok = (ix >= 0) & (ix < grid.nx) & (iz >= 0) & (iz < grid.nz)
    t, dt = samples["t"].to_numpy()[on], samples["dt"].to_numpy()[on]
    back = np.zeros(len(t), bool)
    back[ok] = first_touch[ix[ok], iz[ok]] < t[ok] - config.REVISIT_AFTER_S
    return 100.0 * float(dt[back].sum()) / float(dt.sum())


def press_hop(proc: Processed) -> float:
    """Median distance between one press and the next. Small = a careful, ordered search."""
    p = [q for q in proc.presses if q.breast]
    if len(p) < 2:
        return np.nan
    x, z = np.array([q.x for q in p]), np.array([q.z for q in p])
    return float(np.median(np.hypot(np.diff(x), np.diff(z))))


def quadrant_depth_pct(proc: Processed, geometry: Geometry) -> float:
    """Share of quadrants (both breasts) that got at least one medium or deep press."""
    s = proc.samples
    on = s["contact"].to_numpy() & (s["breast"].to_numpy() != "")
    hit, total = 0, 0
    for k, br in geometry.breasts.items():
        here = on & (s["breast"].to_numpy() == k)
        quad = br.quadrant_of(s["ax"].to_numpy(), s["az"].to_numpy())
        for q in config.QUADRANTS:
            total += 1
            f = s["force"].to_numpy()[here & (quad == q)]
            hit += bool(len(f) and f.max() >= config.LIGHT_MAX_FORCE)
    return 100.0 * hit / total if total else 0.0


def steadiness(samples) -> dict[str, float]:
    """How much force and speed vary while touching a breast, as a coefficient of variation (sd / mean, %).
    Lower = steadier. A large study of clinicians linked steady force and speed to finding the masses."""
    on = samples["contact"].to_numpy() & (samples["breast"].to_numpy() != "")
    out = {"force_cv_pct": np.nan, "speed_cv_pct": np.nan}
    if on.sum() < config.STEADY_MIN_ROWS:
        return out
    force = samples["force"].to_numpy()[on]
    out["force_cv_pct"] = 100.0 * float(force.std() / force.mean()) if force.mean() > 0 else np.nan
    x, z, dt = samples["ax"].to_numpy(), samples["az"].to_numpy(), samples["dt"].to_numpy()
    step = np.r_[0.0, np.hypot(np.diff(x), np.diff(z))]
    speed = pd.Series(np.where(step < config.MAX_STEP_MM, step / np.maximum(dt, 1e-3), np.nan))
    speed = speed.rolling(config.STEADY_WINDOW_ROWS, center=True, min_periods=1).mean().to_numpy()[on]
    speed = speed[np.isfinite(speed)]
    out["speed_cv_pct"] = 100.0 * float(speed.std() / speed.mean()) if len(speed) and speed.mean() > 0 else np.nan
    return out


def technique_metrics(proc: Processed, geometry: Geometry, grid, first_touch: np.ndarray,
                      coverage_pct: float, exam_time: float) -> dict[str, float]:
    s = proc.samples
    path = path_length(s)
    on = s["contact"].to_numpy()
    dt = s["dt"].to_numpy()
    first_t = float(s["t"].to_numpy()[on][0]) if on.any() else 0.0
    side = {k: float(dt[on & (s["breast"].to_numpy() == k)].sum()) for k in geometry.breasts}
    on_breast = sum(side.values())
    right_finger = float(dt[s["contact2"].to_numpy()].sum())
    either = float(dt[s["contact1"].to_numpy()].sum()) + right_finger
    m = {
        "path_m": path / 1000.0,
        "coverage_per_min": coverage_pct / (exam_time / 60.0) if exam_time > 0 else 0.0,
        "path_per_pct_mm": path / coverage_pct if coverage_pct > 0 else np.nan,
        "revisit_pct": revisit_pct(s, first_touch, grid),
        "press_hop_mm": press_hop(proc),
        "quadrant_depth_pct": quadrant_depth_pct(proc, geometry),
        "right_finger_pct": 100.0 * right_finger / either if either else np.nan,
    }
    for share in (50, 90):
        reach = time_to_reach(first_touch, grid.any_breast, share / 100)
        m[f"t{share}_s"] = reach - first_t if np.isfinite(reach) else np.nan
    for k in geometry.breasts:
        m[f"side_{k}_pct"] = 100.0 * side[k] / on_breast if on_breast else np.nan
    m.update(steadiness(s))
    return m


@dataclass(frozen=True)
class Check:
    label: str
    passed: bool
    detail: str


def checklist(m: dict[str, float], geometry: Geometry) -> list[Check]:
    """Pass or fail on the basics of a good examination. Thresholds are provisional (config.py)."""
    if m.get("contact_time_s", 0) <= 0:
        return [Check("Contact with the model", False, "No contact was detected.")]
    sides = {br.label: m[f"coverage_{k}_pct"] for k, br in geometry.breasts.items()}
    low_quads = [f"{br.label.lower()} {config.QUADRANT_LABELS[q].lower()}"
                 for k, br in geometry.breasts.items() for q in config.QUADRANTS
                 if m[f"coverage_{k}_{q}_pct"] < config.TIP_QUADRANT_LOW_PCT]
    hop = m.get("press_hop_mm", np.nan)
    return [
        Check("Both breasts examined", min(sides.values()) >= config.CHECK_SIDE_PCT,
              ", ".join(f"{name} {v:.0f}%" for name, v in sides.items())),
        Check("Every quadrant visited", not low_quads,
              "All quadrants covered" if not low_quads else "Low: " + ", ".join(low_quads)),
        Check("Deep pressure used", m["deep_pct"] >= config.TIP_DEEP_MIN_PCT,
              f"{m['deep_pct']:.0f}% of contact time was deep"),
        Check("Firm pressure in each quadrant", m["quadrant_depth_pct"] >= config.CHECK_QUADRANT_DEPTH_PCT,
              f"{m['quadrant_depth_pct']:.0f}% of quadrants got a medium or deep press"),
        Check("Ordered search pattern", bool(np.isfinite(hop) and hop <= config.CHECK_HOP_MM),
              "No presses" if not np.isfinite(hop) else f"median {hop:.0f} mm between presses"),
        Check("Enough time spent", m["exam_time_s"] >= config.TIP_SHORT_EXAM_S,
              f"{m['exam_time_s']:.0f} s hands-on"),
    ]
