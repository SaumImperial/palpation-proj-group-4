"""Tiny hand-made recordings with known answers, written in the study's CSV layout."""

from pathlib import Path

import numpy as np
import pandas as pd

from palpation.io import COLUMN_POSITIONS, N_CORE_COLUMNS
from palpation.model import Examination, Geometry, PadRecording, Participant, SensorLayout

# one breast per side, radius 50, so the sums are easy to check by eye
GEOMETRY = Geometry.from_dict({
    "breasts": {"negZ": {"centre_x": 0, "centre_z": -100, "radius": 50},
                "posZ": {"centre_x": 0, "centre_z": 100, "radius": 50}},
    "lumps": [{"lump_id": 1, "breast": "posZ", "x": -20, "z": 100, "diameter_mm": 10},
              {"lump_id": 2, "breast": "posZ", "x": 30, "z": 100, "diameter_mm": 10}],
})
REST = (250.0, 140.0, 0.0)      # a hand parked away from the model
PAD_LAYOUT = SensorLayout(rows=6, cols=8, pitch_mm=10.0, x0=-30.0, z0=60.0)


def make_samples(points, force=1.0, dt=0.1):
    """points: list of (x, z) for the left finger, one per row, force in N. The right hand stays parked."""
    n = len(points)
    x, z = np.array(points, float).T if n else (np.array([]), np.array([]))
    f = np.broadcast_to(np.asarray(force, float), (n,))
    return pd.DataFrame({"t": np.arange(n) * dt, "x1": x, "y1": 100.0, "z1": z, "f1": f,
                         "x2": REST[0], "y2": REST[1], "z2": REST[2], "f2": 0.0})


def make_exam(samples, level="junior", mode="patient", exam_id="ID901", force_zeroed=True):
    return Examination(exam_id, Path(exam_id + ".csv"), samples, Participant(exam_id, level), 1, mode,
                       force_zeroed=force_zeroed)


def raster(x_from, x_to, z_from, z_to, step=4.0):
    """A back-and-forth sweep that covers a rectangle."""
    return [(x, z) for x in np.arange(x_from, x_to + step, step) for z in np.arange(z_from, z_to + step, step)]


def make_pad(n, press_frames=(), cell=(2, 3), rise=0.003, rest=0.001, dt=0.1):
    """A pad recording with a flat resting level and one sensor pressed in the given frames."""
    frames = np.full((n, PAD_LAYOUT.rows, PAD_LAYOUT.cols), rest, dtype=np.float32)
    for i in press_frames:
        frames[i, cell[0], cell[1]] += rise
    return PadRecording(np.arange(n) * dt, frames), PAD_LAYOUT


def write_raw_csv(path, samples, pad: PadRecording | None = None, blank_pad=False):
    """Save samples like the study files: no header, 17 columns by position, then the pad (if any)."""
    table = np.zeros((len(samples), N_CORE_COLUMNS))
    table[:, 4] = table[:, 12] = 1.0                       # unit quaternions
    for name, col in COLUMN_POSITIONS.items():
        table[:, col] = samples[name].to_numpy()
    lines = []
    for i, row in enumerate(table):
        cells = [repr(float(v)) for v in row]
        if pad is not None:
            cells += [repr(float(v)) for v in pad.frames[i].ravel()]
        elif blank_pad:
            cells += [""] * PAD_LAYOUT.n_sensors
        lines.append(",".join(cells))
    Path(path).write_text("\r\n".join(lines) + "\r\n")
