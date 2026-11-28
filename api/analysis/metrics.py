"""Module C (analysis): Coverage grid, per-examination metrics, feedback tips and group averages."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .. import config
from ..data.models import Dataset, Geometry
from ..processing import HANDS, Processed, process
from .pathing import ideal_route, path_metrics
from .technique import technique_metrics


class CoverageGrid:
    """A grid of small cells over both breasts, looking down on the model.

    Arrays are indexed [ix, iz]: ix along X (head to feet), iz along Z (across).
    """

    def __init__(self, geometry: Geometry, cell: float = config.GRID_CELL_MM):
        self.geometry = geometry
        self.cell = cell
        pad = config.FINGER_RADIUS_MM + cell
        b = list(geometry.breasts.values())
        self.x0 = min(k.centre_x - k.radius for k in b) - pad
        self.z0 = min(k.centre_z - k.radius for k in b) - pad
        x1 = max(k.centre_x + k.radius for k in b) + pad
        z1 = max(k.centre_z + k.radius for k in b) + pad
        self.nx = int(np.ceil((x1 - self.x0) / cell))
        self.nz = int(np.ceil((z1 - self.z0) / cell))
        self.xs = self.x0 + (np.arange(self.nx) + 0.5) * cell
        self.zs = self.z0 + (np.arange(self.nz) + 0.5) * cell
        gx, gz = np.meshgrid(self.xs, self.zs, indexing="ij")

        self.breast_mask = {k: br.contains(gx, gz) for k, br in geometry.breasts.items()}
        self.quadrant_mask = {}
        for k, br in geometry.breasts.items():
            quad = br.quadrant_of(gx, gz)
            for q in config.QUADRANTS:
                self.quadrant_mask[(k, q)] = self.breast_mask[k] & (quad == q)
        self.any_breast = np.any(list(self.breast_mask.values()), axis=0)

        # cells covered by one fingertip, as offsets from the cell under the finger
        r = int(np.ceil(config.FINGER_RADIUS_MM / cell))
        di, dj = np.meshgrid(np.arange(-r, r + 1), np.arange(-r, r + 1), indexing="ij")
        near = np.hypot(di, dj) * cell <= config.FINGER_RADIUS_MM
        self._di, self._dj = di[near], dj[near]

    @property
    def ideal(self):
        """The ideal vertical-strip route over this grid's breasts (worked out once)."""
        if not hasattr(self, "_ideal"):
            self._ideal = ideal_route(self, self.geometry)
        return self._ideal

    @property
    def ideal_mm(self) -> float:
        return self.ideal.length_mm

    @property
    def shape(self) -> tuple[int, int]:
        return self.nx, self.nz

    def _stamp_cells(self, x, z):
        """Cell indices touched by fingertips at (x, z), and which point each belongs to."""
        ix = np.floor((np.asarray(x) - self.x0) / self.cell).astype(int)[:, None] + self._di[None, :]
        iz = np.floor((np.asarray(z) - self.z0) / self.cell).astype(int)[:, None] + self._dj[None, :]
        ok = (ix >= 0) & (ix < self.nx) & (iz >= 0) & (iz < self.nz)
        point = np.broadcast_to(np.arange(len(ix))[:, None], ix.shape)
        return ix[ok], iz[ok], point[ok]

    def dwell(self, samples: pd.DataFrame) -> np.ndarray:
        """Seconds of contact each cell received (both fingers)."""
        flat = np.zeros(self.nx * self.nz)
        for h in HANDS:
            rows = samples[samples[f"contact{h}"].to_numpy()]
            if len(rows):
                ix, iz, p = self._stamp_cells(rows[f"x{h}"], rows[f"z{h}"])
                flat += np.bincount(ix * self.nz + iz, rows["dt"].to_numpy()[p], minlength=len(flat))
        return flat.reshape(self.shape)

    def first_touch(self, samples: pd.DataFrame) -> np.ndarray:
        """Time each cell was first touched; infinity where never touched."""
        grid = np.full(self.shape, np.inf)
        for h in HANDS:
            rows = samples[samples[f"contact{h}"].to_numpy()]
            if len(rows):
                ix, iz, p = self._stamp_cells(rows[f"x{h}"], rows[f"z{h}"])
                np.minimum.at(grid, (ix, iz), rows["t"].to_numpy()[p])
        return grid

    def peak_force(self, samples: pd.DataFrame) -> np.ndarray:
        """Hardest press each cell received; 0 where never touched."""
        flat = np.zeros(self.nx * self.nz)
        for h in HANDS:
            rows = samples[samples[f"contact{h}"].to_numpy()]
            if len(rows):
                ix, iz, p = self._stamp_cells(rows[f"x{h}"], rows[f"z{h}"])
                np.maximum.at(flat, ix * self.nz + iz, rows[f"f{h}"].to_numpy()[p])
        return flat.reshape(self.shape)

    def percent(self, touched: np.ndarray, mask: np.ndarray) -> float:
        n = int(mask.sum())
        return 100.0 * float((touched & mask).sum()) / n if n else 0.0


@dataclass(frozen=True)
class MetricInfo:
    key: str
    label: str
    unit: str = ""
    decimals: int = 1
    group: str = "General"


def metric_catalogue(geometry: Geometry) -> list[MetricInfo]:
    """Every metric in display order, with a readable label."""
    m = [
        MetricInfo("duration_s", "Total duration", "s", 0),
        MetricInfo("exam_time_s", "First to last touch", "s", 0),
        MetricInfo("contact_time_s", "Time in contact", "s", 0),
        MetricInfo("n_presses", "Number of presses", "", 0),
        MetricInfo("coverage_total_pct", "Area palpated (both breasts)", "%", 0, "Coverage"),
    ]
    for k, br in geometry.breasts.items():
        m.append(MetricInfo(f"coverage_{k}_pct", f"Area palpated: {br.label}", "%", 0, "Coverage"))
    for k, br in geometry.breasts.items():
        for q in config.QUADRANTS:
            m.append(MetricInfo(f"coverage_{k}_{q}_pct",
                                f"{br.label}, {config.QUADRANT_LABELS[q].lower()}: area", "%", 0, "Coverage"))
    m += [
        MetricInfo("mean_force", "Mean pressure", config.FORCE_UNIT, 2, "Pressure"),
        MetricInfo("peak_force", "Peak pressure", config.FORCE_UNIT, 2, "Pressure"),
        MetricInfo("light_pct", "Contact time at light pressure", "%", 0, "Pressure"),
        MetricInfo("medium_pct", "Contact time at medium pressure", "%", 0, "Pressure"),
        MetricInfo("deep_pct", "Contact time at deep pressure", "%", 0, "Pressure"),
    ]
    for k, br in geometry.breasts.items():
        for q in config.QUADRANTS:
            m.append(MetricInfo(f"time_{k}_{q}_s",
                                f"{br.label}, {config.QUADRANT_LABELS[q].lower()}: time", "s", 1, "Time per quadrant"))
    for lump in geometry.lumps:
        n = lump.lump_id
        m.append(MetricInfo(f"lump{n}_near_s", f"Lump {n}: time near it", "s", 1, "Lumps"))
        m.append(MetricInfo(f"lump{n}_first_s", f"Lump {n}: time to first contact", "s", 1, "Lumps"))
        m.append(MetricInfo(f"lump{n}_peak_force", f"Lump {n}: peak pressure on it", config.FORCE_UNIT, 2, "Lumps"))
    m += [
        MetricInfo("coverage_per_min", "Area covered per minute", "%", 1, "Technique"),
        MetricInfo("t50_s", "Time to cover half the area", "s", 0, "Technique"),
        MetricInfo("t90_s", "Time to cover 90% of the area", "s", 0, "Technique"),
        MetricInfo("path_m", "Finger travel while touching", "m", 2, "Technique"),
        MetricInfo("path_per_pct_mm", "Travel per 1% of area covered", "mm", 0, "Technique"),
        MetricInfo("revisit_pct", "Time spent going back over areas", "%", 0, "Technique"),
        MetricInfo("press_hop_mm", "Distance between presses (median)", "mm", 0, "Technique"),
        MetricInfo("quadrant_depth_pct", "Quadrants given a firm press", "%", 0, "Technique"),
        MetricInfo("right_finger_pct", "Contact by the right finger", "%", 0, "Technique"),
        MetricInfo("force_cv_pct", "Force variation (lower = steadier)", "%", 0, "Technique"),
        MetricInfo("speed_cv_pct", "Speed variation (lower = steadier)", "%", 0, "Technique"),
    ]
    m += [MetricInfo(f"side_{k}_pct", f"Share of time on the {br.label.lower()}", "%", 0, "Technique")
          for k, br in geometry.breasts.items()]
    m += [MetricInfo(f"under_{k}_s", f"Time under the {br.label.lower()} (estimate)", "s", 0, "Technique")
          for k, br in geometry.breasts.items()]
    m += [
        MetricInfo("path_efficiency_pct", "Path efficiency (ideal travel / actual)", "%", 0, "Search path"),
        MetricInfo("strip_order_pct", "Areas worked in lane order", "%", 0, "Search path"),
        MetricInfo("vertical_share_pct", "Movement that is up and down", "%", 0, "Search path"),
        MetricInfo("radial_share_pct", "Movement to or from the nipple", "%", 0, "Search path"),
        MetricInfo("frechet_mm", "Distance from the ideal route: Fréchet", "mm", 0, "Search path"),
        MetricInfo("dtw_mm", "Distance from the ideal route: DTW (average)", "mm", 1, "Search path"),
    ]
    m.append(MetricInfo("n_glitches", "Tracker glitches removed", "", 0, "Data quality"))
    return m


def compute_metrics(proc: Processed, geometry: Geometry, grid: CoverageGrid | None = None) -> dict[str, float]:
    """All numbers for one examination as a flat dict. Missing values are NaN."""
    grid = grid or CoverageGrid(geometry)
    s = proc.samples
    dt, t = s["dt"].to_numpy(), s["t"].to_numpy()
    contact, force = s["contact"].to_numpy(), s["force"].to_numpy()
    contact_time = float(dt[contact].sum())
    first_touch_t = float(t[contact][0]) if contact.any() else np.nan

    m: dict[str, float] = {
        "duration_s": proc.duration,
        "exam_time_s": float(t[contact][-1] - t[contact][0]) if contact.any() else 0.0,
        "contact_time_s": contact_time,
        "n_presses": float(len(proc.presses)),
        "n_glitches": float(proc.n_glitches),
    }

    touched = grid.dwell(s) > 0
    m["coverage_total_pct"] = grid.percent(touched, grid.any_breast)
    for k in geometry.breasts:
        m[f"coverage_{k}_pct"] = grid.percent(touched, grid.breast_mask[k])
        for q in config.QUADRANTS:
            m[f"coverage_{k}_{q}_pct"] = grid.percent(touched, grid.quadrant_mask[(k, q)])

    m["mean_force"] = float(np.average(force[contact], weights=dt[contact])) if contact_time else 0.0
    m["peak_force"] = float(force.max()) if len(force) else 0.0
    light = contact & (force < config.LIGHT_MAX_FORCE)
    deep = contact & (force >= config.MEDIUM_MAX_FORCE)
    medium = contact & ~light & ~deep
    for name, mask in (("light", light), ("medium", medium), ("deep", deep)):
        m[f"{name}_pct"] = 100.0 * float(dt[mask].sum()) / contact_time if contact_time else 0.0

    ax, az, label = s["ax"].to_numpy(), s["az"].to_numpy(), s["breast"].to_numpy()
    for k, br in geometry.breasts.items():
        here = contact & (label == k)
        quad = br.quadrant_of(ax, az)
        for q in config.QUADRANTS:
            m[f"time_{k}_{q}_s"] = float(dt[here & (quad == q)].sum())

    for lump in geometry.lumps:
        reach = lump.radius + config.LUMP_NEAR_MARGIN_MM
        near = np.zeros(len(s), bool)
        on_force = np.zeros(len(s))
        for h in HANDS:
            hit = s[f"contact{h}"].to_numpy() & (
                np.hypot(s[f"x{h}"].to_numpy() - lump.x, s[f"z{h}"].to_numpy() - lump.z) <= reach)
            near |= hit
            on_force = np.maximum(on_force, np.where(hit, s[f"f{h}"].to_numpy(), 0.0))
        n = lump.lump_id
        m[f"lump{n}_near_s"] = float(dt[near].sum())
        m[f"lump{n}_first_s"] = float(t[near][0] - first_touch_t) if near.any() else np.nan
        m[f"lump{n}_peak_force"] = float(on_force.max()) if near.any() else np.nan

    first = grid.first_touch(s)
    m.update(technique_metrics(proc, geometry, grid, first, m["coverage_total_pct"], m["exam_time_s"]))
    m.update(path_metrics(proc, geometry, grid, first, m["coverage_total_pct"], m["path_m"] * 1000, grid.ideal_mm))
    # time under each breast needs the 3D model and this recording's model position: the store fills it in
    m.update({f"under_{k}_s": np.nan for k in geometry.breasts})
    return m


def feedback(m: dict[str, float], geometry: Geometry) -> list[str]:
    """Short plain-English tips based on the numbers."""
    tips = []
    if m["contact_time_s"] <= 0:
        return ["No contact with the model was detected in this recording."]

    total = m["coverage_total_pct"]
    if total >= config.TIP_COVERAGE_GOOD_PCT:
        tips.append(f"Good coverage: {total:.0f}% of the breast area was palpated.")
    else:
        tips.append(f"Only {total:.0f}% of the breast area was palpated. Aim for a systematic "
                    f"pattern (for example vertical strips) so that no area is skipped.")
    for k, br in geometry.breasts.items():
        low = [config.QUADRANT_LABELS[q].lower() for q in config.QUADRANTS
               if m[f"coverage_{k}_{q}_pct"] < config.TIP_QUADRANT_LOW_PCT]
        if len(low) == len(config.QUADRANTS):
            tips.append(f"The {br.label.lower()} was barely examined.")
        elif low:
            tips.append(f"{br.label}: the {' and '.join(low)} area was largely missed.")

    if m["deep_pct"] < config.TIP_DEEP_MIN_PCT:
        tips.append("Almost no deep pressure was used. Deeper lumps can only be felt with firm pressure; "
                    "try light, then medium, then deep at each spot.")
    elif m["light_pct"] > config.TIP_LIGHT_MAX_PCT:
        tips.append("Most of the contact was at light pressure. Vary the pressure more at each spot.")
    else:
        tips.append("Pressure was varied between light, medium and deep.")

    missed = [str(l.lump_id) for l in geometry.lumps if not m[f"lump{l.lump_id}_near_s"] > 0]
    if geometry.lumps and not missed:
        tips.append("The fingers passed over every lump position.")
    elif missed:
        tips.append(f"The fingers never pressed over {_lump_words(missed)}.")
    shallow = [str(l.lump_id) for l in geometry.lumps
               if m[f"lump{l.lump_id}_near_s"] > 0 and m[f"lump{l.lump_id}_peak_force"] < config.LIGHT_MAX_FORCE]
    if shallow:
        tips.append(f"{_lump_words(shallow).capitalize()} only received light pressure, "
                    f"which may not be enough to feel a lump there.")

    if m["exam_time_s"] < config.TIP_SHORT_EXAM_S:
        tips.append(f"The examination took {m['exam_time_s']:.0f} seconds of hands-on time, which is short. "
                    f"Slow down and spend longer on each area.")
    return tips


def _lump_words(ids: list[str]) -> str:
    return f"lump {ids[0]}" if len(ids) == 1 else f"lumps {', '.join(ids[:-1])} and {ids[-1]}"


INFO_COLUMNS = ["exam_id", "participant_id", "level", "mode"]


def feature_table(dataset: Dataset, trim: bool = False) -> pd.DataFrame:
    """One row per examination: who, which mode, and every metric. Ready for later ML use."""
    grid = CoverageGrid(dataset.geometry)
    rows = []
    for exam in dataset.exams:
        proc = process(exam, dataset.geometry, trim)
        rows.append(table_row(exam, compute_metrics(proc, dataset.geometry, grid)))
    return pd.DataFrame(rows)


def table_row(exam, m: dict[str, float]) -> dict:
    return {"exam_id": exam.exam_id, "participant_id": exam.participant.participant_id,
            "level": exam.level, "mode": exam.mode, **m}


def group_means(table: pd.DataFrame, by: str) -> pd.DataFrame:
    """Average of every metric for each value of a column such as 'level' or 'mode'."""
    numeric = table.drop(columns=[c for c in INFO_COLUMNS if c in table.columns and c != by])
    return numeric.groupby(by).mean(numeric_only=True)


def reference_average(table: pd.DataFrame, level: str = "senior") -> dict[str, float] | None:
    """Average metrics of one experience group, or None if the group is empty."""
    rows = table[table["level"] == level]
    if rows.empty:
        return None
    return rows.drop(columns=INFO_COLUMNS).mean(numeric_only=True).to_dict()
