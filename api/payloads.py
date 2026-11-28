"""Turning our Python objects into plain JSON for the browser."""

from __future__ import annotations

import math

import numpy as np

from . import config
from .analysis import metrics, pathing, technique
from .data import io
from .store import ExamData, Store


def clean(value):
    """JSON has no NaN or infinity: send null instead."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return None if not math.isfinite(value) else float(value)
    if isinstance(value, np.integer):
        return int(value)
    return value


def column(values, places: int) -> list:
    return np.round(np.asarray(values, float), places).tolist()


def settings() -> dict:
    """The display settings the browser needs, straight from config.py."""
    return {
        "forceUnit": config.FORCE_UNIT, "contactForce": config.CONTACT_FORCE,
        "lightMax": config.LIGHT_MAX_FORCE, "mediumMax": config.MEDIUM_MAX_FORCE,
        "forceAxisMax": config.FORCE_AXIS_MAX, "fingerRadius": config.FINGER_RADIUS_MM,
        "defaultTrail": config.DEFAULT_TRAIL_S, "speeds": list(config.SPEEDS),
        "handNames": {str(k): v for k, v in config.HAND_NAMES.items()},
        "handColours": {str(k): v for k, v in config.HAND_COLOURS.items()},
        "levelColours": config.LEVEL_COLOURS, "missedColour": config.MISSED_COLOUR,
        "lumpColour": config.LUMP_COLOUR, "ghostColour": config.GHOST_COLOUR, "appName": config.APP_NAME,
        "padColours": list(config.PAD_COLOURS), "padDisplayMax": 255,    # pad bytes are pre-scaled
        "viewer": config.VIEWER_3D,
    }


def dataset(store: Store) -> dict:
    d, g = store.require(), store.grid
    found = io.available_versions(store.path or d.folder)
    return {
        "version": store.version,
        "versions": [{"key": k, "label": label, "available": k in found}
                     for k, (_, label) in config.VERSIONS.items()],
        "hasLumps": bool(d.geometry.lumps),
        "folder": str(d.folder),
        "problems": d.problems,
        "notes": d.notes,
        "settings": settings(),
        "estimates": [e for e in config.ESTIMATES if e.get("geometry") is None or e["geometry"] in d.geometry.estimated],
        "exams": [{"id": e.exam_id, "participant": e.participant.participant_id, "level": e.level,
                   "mode": e.mode, "title": e.title, "hasPad": e.pad_path is not None} for e in d.exams],
        "breasts": [{"key": b.key, "label": b.label, "cx": b.centre_x, "cz": b.centre_z, "radius": b.radius}
                    for b in d.geometry.breasts.values()],
        "lumps": [{"id": l.lump_id, "x": l.x, "z": l.z, "radius": l.radius} for l in d.geometry.lumps],
        "grid": {"x0": g.x0, "z0": g.z0, "cell": g.cell, "nx": g.nx, "nz": g.nz,
                 "anyBreast": g.any_breast.astype(int).ravel().tolist()},
        "pad": {"x0": d.geometry.pad.x0, "z0": d.geometry.pad.z0, "pitch": d.geometry.pad.pitch_mm,
                "rows": d.geometry.pad.rows, "cols": d.geometry.pad.cols},
        "catalogue": [{"key": i.key, "label": i.label, "unit": i.unit, "decimals": i.decimals, "group": i.group}
                      for i in metrics.metric_catalogue(d.geometry)],
    }


def surface(store: Store) -> dict | None:
    s = store.require().surface
    if s is None:
        return None
    return {"x0": float(s.x[0]), "dx": float(s.x[1] - s.x[0]), "z0": float(s.z[0]), "dz": float(s.z[1] - s.z[0]),
            "nx": len(s.x), "nz": len(s.z), "height": column(s.height.ravel(), 1),
            "body": None if s.body is None else s.body.astype(int).ravel().tolist()}


def exam(store: Store, d: ExamData, trim: bool = False) -> dict:
    s = d.proc.samples
    geometry = store.require().geometry
    on = s["t"].to_numpy()[s["contact"].to_numpy()]
    curve_t, curve_pct = technique.coverage_curve(d.first_touch, store.grid.any_breast,
                                                  float(on[0]) if len(on) else 0.0, d.proc.duration)
    first = np.where(np.isfinite(d.first_touch), d.first_touch, -1.0)       # -1 = never touched
    return clean({
        "id": d.exam.exam_id, "title": d.exam.title, "level": d.exam.level, "mode": d.exam.mode,
        "duration": d.proc.duration, "hasPad": d.exam.pad_path is not None,
        "samples": {"t": column(s["t"], 3),
                    **{f"{c}{h}": column(s[f"{c}{h}"], 1) for h in (1, 2) for c in "xyz"},
                    **{f"f{h}": column(s[f"f{h}"], 4) for h in (1, 2)},
                    "dt": column(s["dt"], 3),
                    # under a breast (estimate): 1 = left finger, 2 = right finger, 3 = both; absent without the model
                    **({"u": (d.under[:, 0] + 2 * d.under[:, 1]).astype(int).tolist()} if d.under is not None else {})},
        "phases": [{"breast": p.breast, "label": geometry.breasts[p.breast].label,
                    "start": p.t_start, "end": p.t_end} for p in d.proc.phases],
        "presses": len(d.proc.presses),
        "pressList": [{"t": round(p.t_peak, 2), "start": round(p.t_start, 2), "end": round(p.t_end, 2),
                       "x": round(p.x, 1), "y": round(p.y, 1), "z": round(p.z, 1),
                       "peak": round(p.peak_force, 3), "hand": p.hand, "breast": p.breast} for p in d.proc.presses],
        # seconds between the start of the original file and time 0 here (for lining up the video)
        "timeShift": round(float(s["t_raw"].iloc[0] - s["t"].iloc[0]), 3) if len(s) else 0.0,
        "metrics": d.metrics,
        "tips": metrics.feedback(d.metrics, geometry),
        "dwell": column(d.dwell.ravel(), 2),
        "firstTouch": column(first.ravel(), 2),
        "peak": column(store.grid.peak_force(s).ravel(), 2),
        "checklist": [{"label": c.label, "passed": c.passed, "detail": c.detail}
                      for c in technique.checklist(d.metrics, geometry)],
        "coverageCurve": {"t": column(curve_t, 2), "pct": column(curve_pct, 1)},
        # the search pattern label (strip / circular / radial / mixed) from analysis/patterns.py, as in the Paths tab
        "pattern": ((store.patterns(d.exam.exam_id, trim).get("overall") or {}).get("pattern") or {}).get("label"),
    })


def route_xz(x, z, breast) -> dict:
    """A route as x and z lists, with NaN where it jumps from one breast to the other so no line is drawn."""
    x, z, breast = np.asarray(x, float), np.asarray(z, float), np.asarray(breast, dtype=object)
    cut = np.flatnonzero(breast[1:] != breast[:-1]) + 1
    return {"x": np.insert(x, cut, np.nan).round(1).tolist(), "z": np.insert(z, cut, np.nan).round(1).tolist()}


def ideal(store: Store) -> dict:
    r = store.ideal()
    return clean({**route_xz(r.x, r.z, r.breast), "lengthMm": r.length_mm})


def learned(store: Store, trim: bool) -> dict:
    r = store.learned_route(trim)
    breast = [z.split(":")[0] for z in r["zones"]]
    return clean({**route_xz(r["x"], r["z"], breast), "zones": r["zones"], "from": r["from"]})
