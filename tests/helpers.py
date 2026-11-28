"""Synthetic recordings that follow a chosen path, for the path and ML tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from api.data import io
from api.processing import process

from .conftest import RATE_HZ, REST_S, write_csv


def trace(points, force=1.0) -> np.ndarray:
    """The left finger rests, then follows `points` (x, z in mm), one point per sample at `force`."""
    pts = np.asarray(points, float)
    rest = int(REST_S * RATE_HZ)
    n = rest + len(pts)
    rows = np.zeros((n, 17))
    rows[:, 0] = np.arange(n) / RATE_HZ
    rows[:rest, 1], rows[:rest, 3] = pts[0, 0], pts[0, 1]
    rows[rest:, 1], rows[rest:, 3] = pts[:, 0], pts[:, 1]
    rows[:, 2] = 60.0
    rows[:, 4] = 1.0
    rows[rest:, 8] = force
    rows[:, 9:12] = [150.0, 40.0, 0.0]
    rows[:, 12] = 1.0
    return rows


def load(folder: Path, recordings: dict[str, np.ndarray]):
    """Write the recordings into a data folder and process them. Returns (dataset, {exam_id: Processed})."""
    for eid, rows in recordings.items():
        write_csv(folder / "raw data" / f"{eid}.csv", rows)
    d = io.load_dataset(folder, "raw")
    return d, {e.exam_id: process(e, d.geometry) for e in d.exams}


def strips(z_from, z_to, step=2):
    """Up-and-down strips 10 mm apart over the left breast (centre x=3, z=95), `step` mm along each strip."""
    pts = []
    for i, z in enumerate(range(z_from, z_to + 1, 10)):
        xs = list(range(-37, 44, step))
        pts += [(x, z) for x in (xs if i % 2 == 0 else xs[::-1])]
    return pts


def presses(points, gap=3):
    """One short press at each point, lifting in between. Returns (points, force)."""
    rows, force = [], []
    for p in points:
        rows += [p] * (4 + gap)
        force += [1.0] * 4 + [0.0] * gap
    return rows, np.array(force)
