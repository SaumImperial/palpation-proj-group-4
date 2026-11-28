"""Module C (analysis): search paths: the ideal vertical-strip route, how closely an examiner followed it,
what pattern they used, and a route learnt from the most efficient examiners."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .. import config
from ..data.models import Geometry
from ..processing import HANDS, Processed


@dataclass
class Route:
    """An ordered path over the model. breast[i] says which breast point i is on."""
    x: np.ndarray
    z: np.ndarray
    breast: np.ndarray

    @property
    def length_mm(self) -> float:
        same = self.breast[1:] == self.breast[:-1]          # the jump between breasts is not examining
        return float(np.hypot(np.diff(self.x), np.diff(self.z))[same].sum())


def _outer_sign(geometry: Geometry, key: str) -> float:
    """+1 if the outer edge of this breast is at larger Z, -1 if at smaller Z."""
    return 1.0 if geometry.breasts[key].centre_z > 0 else -1.0


def ideal_route(grid, geometry: Geometry, lane: float = config.LANE_MM) -> Route:
    """Vertical strips over each breast: lanes running head to feet, from the outer edge to the middle,
    spaced so neighbouring lanes overlap. Right breast first, then left."""
    xs, zs, labels = [], [], []
    step = grid.cell
    for key in sorted(geometry.breasts):                          # negZ (right breast) first
        mask = grid.breast_mask[key]
        cols = np.flatnonzero(mask.any(axis=0))
        if not len(cols):
            continue
        z_lo, z_hi = grid.zs[cols[0]], grid.zs[cols[-1]]
        lanes = np.arange(z_lo + lane / 2, z_hi + 1e-6, lane)
        if _outer_sign(geometry, key) > 0:
            lanes = lanes[::-1]                                   # start at the outer edge
        down = True
        for z in lanes:
            col = int(np.clip(np.floor((z - grid.z0) / grid.cell), 0, grid.nz - 1))
            rows = np.flatnonzero(mask[:, col])
            if not len(rows):
                continue
            x = np.arange(grid.xs[rows[0]], grid.xs[rows[-1]] + 1e-6, step)
            xs.append(x if down else x[::-1])
            zs.append(np.full(len(x), z))
            labels.append(np.full(len(x), key, dtype=object))
            down = not down
    if not xs:
        return Route(np.array([]), np.array([]), np.array([], dtype=object))
    return Route(np.concatenate(xs), np.concatenate(zs), np.concatenate(labels))


def direction_shares(proc: Processed, geometry: Geometry) -> dict[str, float]:
    """How the examiner moved from one press to the next on the same breast, as shares of squared movement
    (each pair adds to 100): up-down vs across, and towards/away from the nipple (radial) vs around it.
    50 = no preference. Press to press shows the route; row to row is swamped by small circling motions."""
    sums = {"vertical": 0.0, "across": 0.0, "radial": 0.0, "around": 0.0}
    hops = 0
    presses = [q for q in proc.presses if q.breast]
    for a, b in zip(presses[:-1], presses[1:]):
        dx, dz = b.x - a.x, b.z - a.z
        d = float(np.hypot(dx, dz))
        if a.breast != b.breast or not config.HOP_MIN_MM <= d <= config.HOP_MAX_MM:
            continue
        hops += 1
        sums["vertical"] += dx * dx
        sums["across"] += dz * dz
        br = geometry.breasts[a.breast]
        rx, rz = a.x - br.centre_x, a.z - br.centre_z
        r = float(np.hypot(rx, rz))
        if r > 5:                                                 # direction is meaningless at the nipple itself
            radial = (dx * rx + dz * rz) / r
            sums["radial"] += radial * radial
            sums["around"] += d * d - radial * radial
    out = {}
    for a, b in (("vertical", "across"), ("radial", "around")):
        total = sums[a] + sums[b]
        out[f"{a}_share_pct"] = 100.0 * sums[a] / total if total and hops >= config.HOP_MIN_COUNT else np.nan
    return out


def pattern_name(m: dict[str, float]) -> str:
    """The search pattern the movement looks most like. Mixed when nothing stands out."""
    v, r = m.get("vertical_share_pct", np.nan), m.get("radial_share_pct", np.nan)
    if not (np.isfinite(v) and np.isfinite(r)):
        return "not enough movement"
    options = {"vertical strips": v, "horizontal strips": 100 - v, "spokes from the nipple": r, "circles": 100 - r}
    name, score = max(options.items(), key=lambda kv: kv[1])
    return name if score >= config.PATTERN_CLEAR_PCT else "mixed"


def strip_order_pct(first_touch: np.ndarray, grid, geometry: Geometry) -> float:
    """How closely the order the area was first touched matches lanes worked one after another
    (either direction across each breast). 100 = perfect lane order, 0 = no order."""
    scores, weights = [], []
    for key, mask in grid.breast_mask.items():
        cells = mask & np.isfinite(first_touch)
        if cells.sum() < 10:
            continue
        lane = np.floor((grid.zs[np.nonzero(cells)[1]] - grid.z0) / config.LANE_MM)
        t = first_touch[cells]
        rho = _spearman(lane, t)
        scores.append(abs(rho) if np.isfinite(rho) else 0.0)
        weights.append(cells.sum())
    return 100.0 * float(np.average(scores, weights=weights)) if scores else np.nan


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy()
    if ra.std() == 0 or rb.std() == 0:
        return np.nan
    return float(np.corrcoef(ra, rb)[0, 1])


def resample(x: np.ndarray, z: np.ndarray, n: int) -> np.ndarray:
    """n points evenly spaced along the path (by distance travelled)."""
    d = np.r_[0.0, np.cumsum(np.hypot(np.diff(x), np.diff(z)))]
    if d[-1] <= 0:
        return np.repeat([[x[0], z[0]]], n, axis=0)
    at = np.linspace(0, d[-1], n)
    return np.c_[np.interp(at, d, x), np.interp(at, d, z)]


def frechet(a: np.ndarray, b: np.ndarray) -> float:
    """Discrete Fréchet distance: the shortest leash that lets two walkers follow both paths in order."""
    d = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])
    ca = np.full(d.shape, np.inf)
    ca[0, 0] = d[0, 0]
    for i in range(d.shape[0]):
        for j in range(d.shape[1]):
            if i or j:
                prev = min(ca[i - 1, j] if i else np.inf, ca[i, j - 1] if j else np.inf, ca[i - 1, j - 1] if i and j else np.inf)
                ca[i, j] = max(prev, d[i, j])
    return float(ca[-1, -1])


def dtw(a: np.ndarray, b: np.ndarray) -> float:
    """Dynamic time warping: average distance between matched points after the best stretching of both paths."""
    d = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])
    n, m = d.shape
    cost = np.full((n + 1, m + 1), np.inf)
    steps = np.zeros((n + 1, m + 1))
    cost[0, 0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            options = ((cost[i - 1, j], steps[i - 1, j]), (cost[i, j - 1], steps[i, j - 1]), (cost[i - 1, j - 1], steps[i - 1, j - 1]))
            c, k = min(options, key=lambda o: o[0])
            cost[i, j], steps[i, j] = c + d[i - 1, j - 1], k + 1
    return float(cost[n, m] / steps[n, m])


def route_distance(proc: Processed, geometry: Geometry, ideal: Route, n: int = config.COMPARE_POINTS) -> dict[str, float]:
    """How far the examiner's path on each breast is from the ideal strips, by Fréchet and by DTW.
    The ideal is tried forwards, backwards and flipped head-to-feet, and the closest is kept, so starting
    at the other end is not punished. Breasts are averaged by how long each was examined."""
    s = proc.samples
    on = s["contact"].to_numpy()
    out = {"frechet_mm": [], "dtw_mm": [], "weight": []}
    for key, br in geometry.breasts.items():
        here = on & (s["breast"].to_numpy() == key)
        ref = ideal.breast == key
        if here.sum() < config.STEADY_MIN_ROWS or not ref.any():
            continue
        theirs = resample(s["ax"].to_numpy()[here], s["az"].to_numpy()[here], n)
        base = resample(ideal.x[ref], ideal.z[ref], n)
        flipped = base.copy()
        flipped[:, 0] = 2 * br.centre_x - flipped[:, 0]
        variants = [base, base[::-1], flipped, flipped[::-1]]
        out["frechet_mm"].append(min(frechet(theirs, v) for v in variants))
        out["dtw_mm"].append(min(dtw(theirs, v) for v in variants))
        out["weight"].append(float(here.sum()))
    if not out["weight"]:
        return {"frechet_mm": np.nan, "dtw_mm": np.nan}
    return {k: float(np.average(out[k], weights=out["weight"])) for k in ("frechet_mm", "dtw_mm")}


def path_metrics(proc: Processed, geometry: Geometry, grid, first_touch: np.ndarray,
                 coverage_pct: float, travel_mm: float, ideal_mm: float) -> dict[str, float]:
    m = direction_shares(proc, geometry)
    m.update(route_distance(proc, geometry, grid.ideal))
    # the ideal route's length for the share of the area this examiner covered, against what they travelled
    ok = travel_mm >= config.MIN_TRAVEL_MM
    m["path_efficiency_pct"] = min(100.0, 100.0 * ideal_mm * coverage_pct / 100.0 / travel_mm) if ok else np.nan
    m["strip_order_pct"] = strip_order_pct(first_touch, grid, geometry)
    return m


# a route learnt from examiners: which zone of the breast they move to next

def zone_of(x: np.ndarray, z: np.ndarray, geometry: Geometry) -> np.ndarray:
    """Zone label per point: breast, then a 3 x 3 block of that breast. '' when off both breasts."""
    out = np.full(len(x), "", dtype=object)
    n = config.ROUTE_ZONES
    for key, br in geometry.breasts.items():
        inside = br.contains(x, z, config.BREAST_MARGIN)
        size = 2 * br.radius * config.BREAST_MARGIN / n
        i = np.clip(((x - br.centre_x) / size + n / 2).astype(int), 0, n - 1)
        j = np.clip(((z - br.centre_z) / size + n / 2).astype(int), 0, n - 1)
        out[inside] = [f"{key}:{a}{b}" for a, b in zip(i[inside], j[inside])]
    return out


def zone_centre(zone: str, geometry: Geometry) -> tuple[float, float]:
    key, ij = zone.split(":")
    br, n = geometry.breasts[key], config.ROUTE_ZONES
    size = 2 * br.radius * config.BREAST_MARGIN / n
    return br.centre_x + (int(ij[0]) + 0.5 - n / 2) * size, br.centre_z + (int(ij[1]) + 0.5 - n / 2) * size


def zone_sequence(proc: Processed, geometry: Geometry) -> list[str]:
    """Zones in the order they were worked, ignoring brief visits."""
    s = proc.samples
    on = s["contact"].to_numpy()
    zones = zone_of(s["ax"].to_numpy()[on], s["az"].to_numpy()[on], geometry)
    dt = s["dt"].to_numpy()[on]
    seq: list[str] = []
    run, held = "", 0.0
    for zone, d in zip(zones, dt):
        if zone != run:
            run, held = zone, 0.0
        held += d
        if zone and held >= config.ZONE_MIN_S and (not seq or seq[-1] != zone):
            seq.append(zone)
    return seq


def learn_route(sequences: list[list[str]], geometry: Geometry) -> dict:
    """Learn zone-to-zone moves from the chosen examiners (a first-order Markov model), then walk it:
    start where they most often started and keep taking the most likely move to a zone not yet visited."""
    counts: dict[str, dict[str, int]] = {}
    starts: dict[str, int] = {}
    for seq in sequences:
        if seq:
            starts[seq[0]] = starts.get(seq[0], 0) + 1
        for a, b in zip(seq[:-1], seq[1:]):
            counts.setdefault(a, {})
            counts[a][b] = counts[a].get(b, 0) + 1
    zones = sorted({z for seq in sequences for z in seq})
    if not zones:
        return {"zones": [], "x": [], "z": []}
    current = max(starts, key=starts.get)
    route, seen = [current], {current}
    while len(seen) < len(zones):
        moves = {b: c for b, c in counts.get(current, {}).items() if b not in seen}
        if moves:
            nxt = max(moves, key=moves.get)
        else:                                       # nothing learnt from here: go to the nearest zone not yet visited
            cx, cz = zone_centre(current, geometry)
            nxt = min((z for z in zones if z not in seen), key=lambda z: np.hypot(*(np.subtract(zone_centre(z, geometry), (cx, cz)))))
        route.append(nxt)
        seen.add(nxt)
        current = nxt
    xz = [zone_centre(z, geometry) for z in route]
    return {"zones": route, "x": [p[0] for p in xz], "z": [p[1] for p in xz]}


def best_examiners(table: pd.DataFrame, n: int = config.ROUTE_TEACHERS) -> list[str]:
    """The examiners to learn from: good coverage with little wasted travel (both ranked, ranks added)."""
    usable = table[(table["n_presses"] >= 10) & (table["coverage_total_pct"] >= config.TIP_QUADRANT_LOW_PCT)]
    if usable.empty:
        return []
    score = usable["coverage_total_pct"].rank(ascending=False) + usable["path_efficiency_pct"].rank(ascending=False)
    return usable.loc[score.sort_values(kind="stable").index[:n], "exam_id"].tolist()
