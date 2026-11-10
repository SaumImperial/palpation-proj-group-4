"""Turns backend objects into plain JSON for the front end."""

from __future__ import annotations

import numpy as np

from . import config
from .model import Dataset, Examination, Surface
from .processing import HANDS, PadProcessed, Processed


def _numbers(values, decimals: int) -> list:
    """Rounded list with NaN turned into None, because JSON has no NaN."""
    a = np.round(np.asarray(values, float), decimals)
    return np.where(np.isnan(a), None, a).tolist()


def settings() -> dict:
    return {
        "sampleRateHz": config.SAMPLE_RATE_HZ,
        "forceUnit": config.FORCE_UNIT,
        "contactForce": config.CONTACT_FORCE,
        "lightMaxForce": config.LIGHT_MAX_FORCE,
        "mediumMaxForce": config.MEDIUM_MAX_FORCE,
        "breastLabels": config.BREAST_LABELS,
        "padUnit": config.PAD_UNIT,
        "padContactPeak": config.PAD_CONTACT_PEAK,
    }


def exam_summary(exam: Examination) -> dict:
    t = exam.samples["t"].to_numpy()
    return {
        "id": exam.exam_id,
        "participant": exam.participant.participant_id,
        "level": exam.level,
        "mode": exam.mode,
        "durationS": round(float(t[-1] - t[0]), 1),
        "hasPad": exam.pad_path is not None,
    }


def dataset(data: Dataset) -> dict:
    g = data.geometry
    return {
        "exams": [exam_summary(e) for e in data.exams],
        "breasts": [{"key": b.key, "label": b.label, "x": b.centre_x, "z": b.centre_z, "radius": b.radius}
                    for b in g.breasts.values()],
        "lumps": [{"id": l.lump_id, "breast": l.breast, "x": l.x, "z": l.z,
                   "radius": l.radius, "depth": l.depth_mm} for l in g.lumps],
        "pad": {"rows": g.pad.rows, "cols": g.pad.cols, "pitchMm": g.pad.pitch_mm,
                "x0": g.pad.x0, "z0": g.pad.z0},
        "hasSurface": data.surface is not None,
        "problems": data.problems,
    }


def surface(s: Surface) -> dict:
    """Height map for the 3D model. height[i][j] belongs to x[i], z[j]."""
    return {
        "x": _numbers(s.x, 1),
        "z": _numbers(s.z, 1),
        "height": _numbers(s.height, 1),
        "body": s.body.tolist() if s.body is not None else None,
    }


def exam(e: Examination, proc: Processed) -> dict:
    """Everything the viewer needs to play one examination back."""
    df = proc.samples
    hands = {}
    for h in HANDS:
        hands[str(h)] = {
            "x": _numbers(df[f"x{h}"], 1),
            "y": _numbers(df[f"y{h}"], 1),
            "z": _numbers(df[f"z{h}"], 1),
            "force": _numbers(df[f"f{h}"], 3),
            "contact": df[f"contact{h}"].tolist(),
        }
    return {
        **exam_summary(e),
        "durationS": round(proc.duration, 1),
        "trimmed": proc.trimmed,
        "glitchesRemoved": proc.n_glitches,
        "t": _numbers(df["t"], 2),
        "hands": hands,
        "phases": [{"breast": p.breast, "start": round(p.t_start, 2), "end": round(p.t_end, 2)}
                   for p in proc.phases],
        "presses": [{"start": round(p.t_start, 2), "end": round(p.t_end, 2), "peakForce": round(p.peak_force, 3),
                     "x": round(p.x, 1), "z": round(p.z, 1), "breast": p.breast} for p in proc.presses],
    }


def pad(p: PadProcessed) -> dict:
    """Whole-exam pad maps. Each map is [row][col], the same shape as the sensor grid."""
    return {
        "frames": len(p.frames),
        "missingFrames": p.n_missing,
        "baseline": _numbers(p.baseline, 1),
        "pressureMap": _numbers(p.pressure_map, 1),
        "contactMap": _numbers(p.contact_map, 2),
        "peakMap": _numbers(p.peak_map, 0),
        "total": _numbers(p.total, 0),
        "contact": p.contact.tolist(),
    }
