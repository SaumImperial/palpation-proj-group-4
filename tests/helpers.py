"""Small hand-made recordings with known answers."""

from pathlib import Path

import numpy as np
import pandas as pd

from api.loader import COLUMN_MAP
from api.model import Examination, Geometry, Participant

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
