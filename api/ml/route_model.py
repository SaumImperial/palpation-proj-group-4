"""A trainable route model: learns from the examiners which way to move next (every 10 mm of finger travel),
then plans a full search route for any patient's breast size and position.

Positions are stored relative to each breast (centre = 0, edge = 1, outer side positive), so what is
learnt on the study model carries over to bigger, smaller or differently placed breasts. Step length
and fingertip size stay in millimetres, so a bigger breast needs more steps.

Train from the command line (from the repository folder, venv active):
    python -m api.ml.route_model
"""

from __future__ import annotations

import json
import pickle
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..data.models import Geometry
from ..processing import Processed

SECTORS = 8                                  # move directions: 0 = towards the feet, then turning towards outer
ANGLES = np.arange(SECTORS) * 2 * np.pi / SECTORS
GRID = 48                                    # cells across one breast in the relative frame
FEATURES = ["u", "v", "r", "to_edge", "prev_cos", "prev_sin", "prev_step",
            *[f"visited_{k}" for k in range(SECTORS)], "covered"]


# breast-relative frame

@dataclass(frozen=True)
class Frame:
    cx: float
    cz: float
    radius: float
    outer: float                             # +1 if the outer edge is at larger Z, else -1

    @classmethod
    def of(cls, geometry: Geometry, key: str) -> "Frame":
        b = geometry.breasts[key]
        return cls(b.centre_x, b.centre_z, b.radius, 1.0 if b.centre_z > 0 else -1.0)

    def to_rel(self, x, z):
        return (np.asarray(x, float) - self.cx) / self.radius, self.outer * (np.asarray(z, float) - self.cz) / self.radius

    def to_mm(self, u, v):
        return self.cx + np.asarray(u) * self.radius, self.cz + self.outer * np.asarray(v) * self.radius


class Visited:
    """Which parts of one breast have been pressed, on a GRID x GRID map of the relative frame."""

    def __init__(self, finger_rel: float):
        c = (np.arange(GRID) + 0.5) / GRID * 2.2 - 1.1
        self.u, self.v = np.meshgrid(c, c, indexing="ij")
        self.inside = np.hypot(self.u, self.v) <= 1.0
        self.done = np.zeros((GRID, GRID), bool)
        self.finger = finger_rel

    def near(self, u, v, radius):
        return (self.u - u) ** 2 + (self.v - v) ** 2 <= radius ** 2

    def press(self, u, v) -> None:
        self.done |= self.near(u, v, self.finger) & self.inside

    def gain(self, u, v) -> float:
        """Share of the fingertip area at (u, v) not yet pressed."""
        spot = self.near(u, v, self.finger) & self.inside
        return float((spot & ~self.done).sum() / spot.sum()) if spot.any() else 0.0

    @property
    def covered(self) -> float:
        return float((self.done & self.inside).sum() / self.inside.sum())

    def sectors(self, u, v, reach=0.4) -> np.ndarray:
        """Share already pressed in each direction around (u, v), within `reach`."""
        du, dv = self.u - u, self.v - v
        ring = (du ** 2 + dv ** 2 <= reach ** 2) & self.inside
        k = np.floor((np.arctan2(dv, du) % (2 * np.pi)) / (2 * np.pi / SECTORS) + 0.5).astype(int) % SECTORS
        out = np.zeros(SECTORS)
        for s in range(SECTORS):
            cells = ring & (k == s)
            out[s] = (cells & self.done).sum() / cells.sum() if cells.any() else 1.0
        return out


def features(u: float, v: float, prev: tuple[float, float] | None, visited: Visited) -> np.ndarray:
    r = float(np.hypot(u, v))
    if prev is None:
        pc = ps = step = 0.0
    else:
        step = float(np.hypot(*prev))
        pc, ps = (prev[0] / step, prev[1] / step) if step else (0.0, 0.0)
    return np.array([u, v, r, 1 - r, pc, ps, step, *visited.sectors(u, v), visited.covered])


def sector_of(du: float, dv: float) -> int:
    return int(np.floor((np.arctan2(dv, du) % (2 * np.pi)) / (2 * np.pi / SECTORS) + 0.5)) % SECTORS


# training data from recordings

def press_runs(proc: Processed, geometry: Geometry, step: float = config.ROUTE_STEP_MM) -> list[tuple[str, np.ndarray]]:
    """The touching finger's path on each breast, sampled every `step` mm of travel: (breast, [x, z, t]) runs.
    A run ends when the finger lifts for a while, jumps, or moves to the other breast."""
    s = proc.samples
    on = s["contact"].to_numpy() & (s["breast"].to_numpy() != "")
    x, z, t, br = s["ax"].to_numpy(), s["az"].to_numpy(), s["t"].to_numpy(), s["breast"].to_numpy()
    runs, cur, key, last_t = [], [], None, -np.inf
    for i in np.flatnonzero(on):
        broke = br[i] != key or t[i] - last_t > config.ROUTE_LIFT_S
        if cur and not broke:
            d = np.hypot(x[i] - cur[-1][0], z[i] - cur[-1][1])
            broke = d > config.MAX_STEP_MM + step
        if broke:
            if len(cur) > 1:
                runs.append((key, np.array(cur)))
            cur, key = [(x[i], z[i], t[i])], br[i]
        elif np.hypot(x[i] - cur[-1][0], z[i] - cur[-1][1]) >= step:
            cur.append((x[i], z[i], t[i]))
        last_t = t[i]
    if len(cur) > 1:
        runs.append((key, np.array(cur)))
    return runs


def examples(proc: Processed, geometry: Geometry) -> pd.DataFrame:
    """One row per 10 mm move: what the examiner had already covered (features) and which way they went next."""
    rows = []
    maps: dict[str, Visited] = {}
    for key, pts in press_runs(proc, geometry):
        frame = Frame.of(geometry, key)
        vis = maps.setdefault(key, Visited(config.FINGER_RADIUS_MM / frame.radius))
        u, v = frame.to_rel(pts[:, 0], pts[:, 1])
        prev = None
        vis.press(u[0], v[0])
        for i in range(len(u) - 1):
            hop = float(np.hypot(pts[i + 1, 0] - pts[i, 0], pts[i + 1, 1] - pts[i, 1]))
            du, dv = u[i + 1] - u[i], v[i + 1] - v[i]
            if hop <= config.MAX_STEP_MM + config.ROUTE_STEP_MM:
                f = features(u[i], v[i], prev, vis)
                rows.append({**dict(zip(FEATURES, f)), "sector": sector_of(du, dv), "hop_mm": hop,
                             "gap_s": float(pts[i + 1, 2] - pts[i, 2]), "first": i == 0})
                prev = (du, dv)
            else:
                prev = None
            vis.press(u[i + 1], v[i + 1])
    return pd.DataFrame(rows)


def quality_weights(table: pd.DataFrame) -> dict[str, float]:
    """Learn more from examiners with good coverage and an efficient path: weight 0.5 (worst) to 2 (best)."""
    usable = table[table["n_presses"] >= 10]
    score = (usable["coverage_total_pct"].rank(ascending=False)
             + usable["path_efficiency_pct"].fillna(0).rank(ascending=False)).rank()
    n = max(len(usable) - 1, 1)
    return {e: 0.5 + 1.5 * (1 - (s - 1) / n) for e, s in zip(usable["exam_id"], score)}


def starts(procs: dict[str, Processed], geometry: Geometry, weights: dict[str, float]) -> tuple[float, float]:
    """Where the better examiners usually began on a breast (relative frame, weighted median)."""
    pts, w = [], []
    for eid, proc in procs.items():
        for key, run in press_runs(proc, geometry):
            u, v = Frame.of(geometry, key).to_rel(run[0, 0], run[0, 1])
            if np.hypot(u, v) <= 1.0:
                pts.append((float(u), float(v)))
                w.append(weights.get(eid, 0.0))
    if not pts or not sum(w):
        return (-0.6, 0.6)
    pts, w = np.array(pts), np.array(w)
    order = np.argsort(pts[:, 0]), np.argsort(pts[:, 1])
    return tuple(float(pts[o, k][np.searchsorted(np.cumsum(w[o]), w.sum() / 2)]) for k, o in enumerate(order))


# the model

@dataclass
class RouteModel:
    classifier: object                    # sklearn RandomForestClassifier
    hop_mm: dict[int, float]                 # usual step length for each direction
    gap_s: float                             # average time per step for the examiners
    start: tuple[float, float]
    report: dict = field(default_factory=dict)

    def probabilities(self, f: np.ndarray) -> np.ndarray:
        p = np.full(SECTORS, 1e-3)
        p[self.classifier.classes_] += self.classifier.predict_proba(f[None])[0]
        return p / p.sum()

    def save(self, folder: Path = config.MODEL_DIR) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / config.ROUTE_MODEL_FILE, "wb") as fh:
            pickle.dump(self, fh)
        (folder / config.ROUTE_REPORT_FILE).write_text(json.dumps(self.report, indent=2))
        return folder / config.ROUTE_MODEL_FILE


def load(folder: Path = config.MODEL_DIR) -> RouteModel | None:
    try:
        with open(folder / config.ROUTE_MODEL_FILE, "rb") as fh:
            return pickle.load(fh)
    except Exception:
        return None


def _forest(seed: int = 0):
    from sklearn.ensemble import RandomForestClassifier     # imported here so the app starts without loading it
    return RandomForestClassifier(n_estimators=150, min_samples_leaf=10, max_depth=12, max_features="sqrt", random_state=seed, n_jobs=1)


def _fit(data: pd.DataFrame):
    clf = _forest()
    clf.fit(data[FEATURES].to_numpy(), data["sector"].to_numpy(), sample_weight=data["weight"].to_numpy())
    return clf


def cross_check(data: pd.DataFrame) -> dict:
    """Leave one examiner out: train on the rest, predict that examiner's moves. Compared with two simple guesses."""
    per, hit, near, same, common = [], 0.0, 0.0, 0.0, 0.0
    total = 0
    for eid in sorted(data["exam_id"].unique()):
        test, train = data[data["exam_id"] == eid], data[data["exam_id"] != eid]
        if len(test) < 5 or train["sector"].nunique() < 2:
            continue
        clf = _fit(train)
        guess = clf.predict(test[FEATURES].to_numpy())
        truth = test["sector"].to_numpy()
        off = np.minimum((guess - truth) % SECTORS, (truth - guess) % SECTORS)
        prev = np.where(test["prev_step"] > 0, [sector_of(c, s) for c, s in zip(test["prev_cos"], test["prev_sin"])], -1)
        majority = train["sector"].mode()[0]
        per.append({"exam_id": eid, "moves": int(len(test)), "exact": float((off == 0).mean()),
                    "within_one": float((off <= 1).mean())})
        hit += (off == 0).sum(); near += (off <= 1).sum()
        same += (prev == truth).sum(); common += (truth == majority).sum()
        total += len(test)
    return {"moves_tested": int(total),
            "exact_direction": hit / total if total else None,
            "within_one_direction": near / total if total else None,
            "baseline_repeat_last_move": same / total if total else None,
            "baseline_most_common": common / total if total else None,
            "chance": 1 / SECTORS, "per_examiner": per}


def train(procs: dict[str, Processed], geometry: Geometry, table: pd.DataFrame, check: bool = True) -> RouteModel:
    """Train on every recording given. Better examiners count for more (quality_weights)."""
    weights = quality_weights(table)
    parts = []
    for eid, proc in procs.items():
        if eid not in weights:
            continue
        rows = examples(proc, geometry)
        if len(rows):
            parts.append(rows.assign(exam_id=eid, weight=weights[eid]))
    if not parts:
        raise ValueError("No usable press-to-press moves to learn from.")
    data = pd.concat(parts, ignore_index=True)
    clf = _fit(data)
    hop = {int(k): float(g["hop_mm"].median()) for k, g in data.groupby("sector")}
    model = RouteModel(clf, {k: hop.get(k, float(data["hop_mm"].median())) for k in range(SECTORS)},
                       float(data["gap_s"].clip(upper=config.ROUTE_LIFT_S).mean()), starts(procs, geometry, weights))
    model.report = {
        "trained_at": time.strftime("%Y-%m-%d %H:%M"),
        "examinations": sorted(data["exam_id"].unique().tolist()),
        "moves": int(len(data)),
        "weights": {k: round(v, 2) for k, v in weights.items()},
        "features": FEATURES,
        "importance": dict(sorted(zip(FEATURES, clf.feature_importances_.round(3).tolist()), key=lambda kv: -kv[1])),
        "cross_check": cross_check(data) if check else None,
    }
    model.report["new_patients"] = test_patients(model, geometry)
    return model


# planning a route for a patient

def plan(model: RouteModel, geometry: Geometry, order: tuple[str, ...] | None = None,
         target: float = config.ROUTE_TARGET_COVERAGE, max_steps: int = config.ROUTE_MAX_STEPS) -> dict:
    """Walk the model over each breast in 10 mm steps: take the move the model rates best that still reaches
    new tissue. When every move would only go over old ground, jump to the nearest untouched patch."""
    order = order or tuple(sorted(geometry.breasts))
    xs, zs, breast, jump = [], [], [], []
    summary = {}
    for key in order:
        frame = Frame.of(geometry, key)
        vis = Visited(config.FINGER_RADIUS_MM / frame.radius)
        u, v = model.start
        prev, n, jumps, travel = None, 0, 0, 0.0
        while True:
            vis.press(u, v)
            x, z = frame.to_mm(u, v)
            xs.append(float(x)); zs.append(float(z)); breast.append(key); jump.append(prev is None and n > 0)
            n += 1
            if vis.covered >= target or n >= max_steps:
                break
            p = model.probabilities(features(u, v, prev, vis))
            best, best_score = None, -np.inf
            for k in range(SECTORS):
                step = model.hop_mm[k] / frame.radius
                nu, nv = u + step * np.cos(ANGLES[k]), v + step * np.sin(ANGLES[k])
                if np.hypot(nu, nv) > 1.0:
                    continue
                g = vis.gain(nu, nv)
                if g < config.ROUTE_MIN_GAIN:
                    continue
                score = np.log(p[k]) + config.ROUTE_GAIN_WEIGHT * np.log(g)
                if score > best_score:
                    best, best_score = (nu, nv), score
            if best is None:
                best = _nearest_gap(vis, u, v)
                if best is None:
                    break
                prev = None
                jumps += 1
            else:
                prev = (best[0] - u, best[1] - v)
            travel += float(np.hypot(best[0] - u, best[1] - v)) * frame.radius
            u, v = best
        summary[key] = {"steps": n, "coverage_pct": 100 * vis.covered, "travel_mm": travel, "jumps": jumps}
    steps = sum(s["steps"] for s in summary.values())
    return {"x": xs, "z": zs, "breast": breast, "jump": jump, "per_breast": summary,
            "coverage_pct": float(np.mean([s["coverage_pct"] for s in summary.values()])) if summary else 0.0,
            "travel_mm": float(sum(s["travel_mm"] for s in summary.values())),
            "steps": steps, "minutes": steps * model.gap_s / 60}


def _nearest_gap(vis: Visited, u: float, v: float) -> tuple[float, float] | None:
    """Centre of the nearest patch where most of a fingertip's area is still untouched."""
    open_ = vis.inside & ~vis.done
    if not open_.any():
        return None
    d = (vis.u - u) ** 2 + (vis.v - v) ** 2
    for i in np.argsort(np.where(open_, d, np.inf), axis=None)[: int(open_.sum())]:
        a, b = np.unravel_index(i, d.shape)
        if vis.gain(vis.u[a, b], vis.v[a, b]) >= 0.5:
            return float(vis.u[a, b]), float(vis.v[a, b])
    return None


TEST_PATIENTS = {
    "Study model": None,
    "Small (radius 50 mm)": {"radius": 50},
    "Large (radius 90 mm)": {"radius": 90},
    "Uneven sizes (60 and 80 mm)": {"radius": (60, 80)},
    "Wider apart (+30 mm each side)": {"spread": 30},
}


def patient(geometry: Geometry, change: dict | None) -> Geometry:
    """A made-up patient: the study geometry with breasts resized or moved."""
    if not change:
        return geometry
    d = {"breasts": {}, "lumps": []}
    radius = change.get("radius")
    for i, (k, b) in enumerate(sorted(geometry.breasts.items())):
        r = radius[i] if isinstance(radius, tuple) else radius or b.radius
        z = b.centre_z + np.sign(b.centre_z) * change.get("spread", 0)
        d["breasts"][k] = {"centre_x": b.centre_x, "centre_z": float(z), "radius": float(r)}
    return Geometry.from_dict(d)


def test_patients(model: RouteModel, geometry: Geometry) -> list[dict]:
    """Plan routes for differently sized and placed breasts, against the ideal strips for the same patient."""
    from ..analysis.metrics import CoverageGrid
    from ..analysis.pathing import ideal_route
    out = []
    for name, change in TEST_PATIENTS.items():
        g = patient(geometry, change)
        r = plan(model, g)
        ideal = ideal_route(CoverageGrid(g), g).length_mm
        out.append({"patient": name, "coverage_pct": round(r["coverage_pct"], 1), "steps": r["steps"],
                    "travel_m": round(r["travel_mm"] / 1000, 2), "ideal_strips_m": round(ideal / 1000, 2),
                    "minutes": round(r["minutes"], 1)})
    return out


def train_from_folder(folder: Path | str = config.DATA_DIR, version: str = config.DEFAULT_VERSION) -> RouteModel:
    from .. import processing
    from ..analysis import metrics
    from ..data import io
    dataset = io.load_dataset(folder, version)
    procs = {e.exam_id: processing.process(e, dataset.geometry) for e in dataset.exams}
    model = train(procs, dataset.geometry, metrics.feature_table(dataset))
    model.save()
    return model


if __name__ == "__main__":
    from api.ml import route_model as saved_as          # so the saved file points at api.ml.route_model, not __main__
    m = saved_as.train_from_folder()
    r = m.report
    c = r["cross_check"]
    print(f"Trained on {len(r['examinations'])} examinations, {r['moves']} moves.")
    print(f"Leave-one-examiner-out: exact direction {c['exact_direction']:.0%}, within one {c['within_one_direction']:.0%}; "
          f"repeat-last-move guess {c['baseline_repeat_last_move']:.0%}, most-common guess {c['baseline_most_common']:.0%}, "
          f"chance {c['chance']:.0%}.")
    print("Most useful features:", ", ".join(list(r["importance"])[:5]))
    print(pd.DataFrame(r["new_patients"]).to_string(index=False))
    print("Saved to", config.MODEL_DIR / config.ROUTE_MODEL_FILE)
