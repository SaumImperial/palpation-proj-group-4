"""Small hand-made recordings with known answers."""

from pathlib import Path

import numpy as np
import pandas as pd

from api.loader import COLUMN_MAP
from api.model import Examination, Geometry, PadRecording, Participant, SensorLayout

# one breast per side with radius 50, so results are easy to check by hand
GEOMETRY = Geometry.from_dict({
    "breasts": {"negZ": {"centre_x": 0, "centre_z": -100, "radius": 50},
                "posZ": {"centre_x": 0, "centre_z": 100, "radius": 50}},
    "lumps": [{"lump_id": 1, "breast": "posZ", "x": -20, "z": 100, "diameter_mm": 10}],
})
REST = (250.0, 140.0, 0.0)      # a hand parked away from the model


def make_samples(points, force=0.5, dt=0.1):
    """points is a list of (x, z) for the left finger. The right hand stays parked."""
    n = len(points)
    x, z = np.array(points, float).T
    f = np.broadcast_to(np.asarray(force, float), (n,))
    return pd.DataFrame({"t": np.arange(n) * dt, "x1": x, "y1": 100.0, "z1": z, "f1": f,
                         "x2": REST[0], "y2": REST[1], "z2": REST[2], "f2": 0.02})


def make_exam(samples, level="junior", mode="patient", exam_id="T01_1"):
    return Examination(exam_id, Path(exam_id + ".csv"), samples, Participant("T01", level), 1, mode)


def write_raw_csv(path, samples):
    """Save samples using the raw column names the loader expects."""
    samples.rename(columns=COLUMN_MAP).to_csv(path, index=False)


def make_pad(n, press_frames=(), cell=(2, 3), rise=40, rest=20, dt=0.1):
    """A small pad with a flat resting level and one sensor pressed in the given frames."""
    layout = SensorLayout(rows=6, cols=8, pitch_mm=10.0, x0=-30.0, z0=60.0)
    frames = np.full((n, layout.rows, layout.cols), rest, dtype=np.uint8)
    for i in press_frames:
        frames[i, cell[0], cell[1]] += rise
    return PadRecording(np.arange(n) * dt, frames), layout


def save_pad(path, pad):
    np.savez_compressed(path, time=pad.time, frames=pad.frames)
