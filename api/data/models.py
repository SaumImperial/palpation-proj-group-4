"""Plain data classes shared by the whole app."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config


@dataclass(frozen=True)
class Lump:
    lump_id: int
    breast: str
    x: float
    z: float
    diameter_mm: float
    depth_mm: float = 0.0

    @property
    def radius(self) -> float:
        return self.diameter_mm / 2.0


@dataclass(frozen=True)
class Breast:
    key: str            # "negZ" or "posZ"
    centre_x: float
    centre_z: float
    radius: float

    @property
    def label(self) -> str:
        return config.BREAST_LABELS.get(self.key, self.key)

    def quadrant_of(self, x, z):
        """Quadrant name for each point. Upper = towards the head, outer = away from the midline."""
        x, z = np.asarray(x, float), np.asarray(z, float)
        upper = x < self.centre_x
        outer = (z > self.centre_z) if self.centre_z > 0 else (z < self.centre_z)
        names = np.array(config.QUADRANTS)           # upper_outer, upper_inner, lower_outer, lower_inner
        return names[(~upper).astype(int) * 2 + (~outer).astype(int)]

    def contains(self, x, z, margin: float = 1.0):
        return np.hypot(np.asarray(x) - self.centre_x, np.asarray(z) - self.centre_z) <= self.radius * margin


@dataclass(frozen=True)
class SensorLayout:
    """Grid of pressure sensors under the model: frame[row, col] sits at (cell_x[row], cell_z[col]).

    A pad with a different size is just different numbers. A pad that is not a
    regular grid would subclass this and replace cell_x and cell_z.
    """
    rows: int
    cols: int
    pitch_mm: float
    x0: float           # edge of row 0
    z0: float           # edge of column 0

    @property
    def n_sensors(self) -> int:
        return self.rows * self.cols

    @property
    def cell_x(self) -> np.ndarray:
        return self.x0 + (np.arange(self.rows) + 0.5) * self.pitch_mm

    @property
    def cell_z(self) -> np.ndarray:
        return self.z0 + (np.arange(self.cols) + 0.5) * self.pitch_mm

    @classmethod
    def from_dict(cls, d: dict) -> "SensorLayout":
        return cls(int(d["rows"]), int(d["cols"]), float(d["pitch_mm"]),
                   float(d["x_of_row0"]), float(d["z_of_col0"]))

    @classmethod
    def default(cls) -> "SensorLayout":
        return cls.from_dict(config.DEFAULT_PAD_LAYOUT)


@dataclass(frozen=True)
class PadRecording:
    """Raw pressure-pad frames for one examination."""
    time: np.ndarray        # seconds, same clock as the recording CSV
    frames: np.ndarray      # [frame, row, col], one byte per sensor
    n_missing: int = 0      # frames that seem to have been dropped


@dataclass(frozen=True)
class Geometry:
    breasts: dict[str, Breast]
    lumps: tuple[Lump, ...] = ()
    pad: SensorLayout = field(default_factory=SensorLayout.default)

    @classmethod
    def from_dict(cls, data: dict) -> "Geometry":
        breasts = {k: Breast(k, float(b["centre_x"]), float(b["centre_z"]), float(b["radius"]))
                   for k, b in data["breasts"].items()}
        lumps = tuple(Lump(int(l["lump_id"]), str(l["breast"]), float(l["x"]), float(l["z"]),
                           float(l["diameter_mm"]), float(l.get("depth_mm", 0.0)))
                      for l in data.get("lumps", []))
        pad = SensorLayout.from_dict(data["pressure_pad"]) if "pressure_pad" in data else SensorLayout.default()
        return cls(breasts, lumps, pad)

    @classmethod
    def default(cls) -> "Geometry":
        return cls.from_dict(config.DEFAULT_GEOMETRY)


@dataclass(frozen=True)
class Surface:
    """Skin height map of the model: height[i, j] at (x[i], z[j]), all in mm."""
    x: np.ndarray
    z: np.ndarray
    height: np.ndarray
    body: np.ndarray | None = None      # True where the model really is


@dataclass(frozen=True)
class Participant:
    participant_id: str
    experience_level: str = "unknown"     # "junior", "senior" or "unknown"
    job_title: str = ""
    years_of_practice: float | None = None


@dataclass
class Examination:
    """One recording. `samples` uses the standard column names from io.py."""
    exam_id: str
    path: Path
    samples: pd.DataFrame
    participant: Participant
    exam_number: int | None = None
    mode: str = "unknown"                 # "patient", "teaching" or "unknown"
    pad_path: Path | None = None          # file holding the pad columns, read only when needed
    version: str = ""                     # "raw", "hff" or "maf"
    force_zeroed: bool = True             # False: the resting force offset is still in the data

    @property
    def level(self) -> str:
        return self.participant.experience_level

    @property
    def title(self) -> str:
        known = [w for w in (self.level, f"{self.mode} mode") if not w.startswith("unknown")]
        return f"{self.exam_id}  ({', '.join(known)})" if known else self.exam_id


@dataclass
class Dataset:
    folder: Path
    exams: list[Examination]
    geometry: Geometry
    surface: Surface | None = None
    problems: list[str] = field(default_factory=list)   # files that were skipped, in plain words
    notes: list[str] = field(default_factory=list)      # files that were repaired while loading

    def exam(self, exam_id: str) -> Examination:
        for e in self.exams:
            if e.exam_id == exam_id:
                return e
        raise KeyError(exam_id)
