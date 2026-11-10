"""Data classes shared by the backend."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import config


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
        """Quadrant name for each point. Upper is towards the head, outer is away from the midline."""
        x, z = np.asarray(x, float), np.asarray(z, float)
        upper = x < self.centre_x
        if self.centre_z > 0:
            outer = z > self.centre_z
        else:
            outer = z < self.centre_z
        names = np.array(config.QUADRANTS)
        return names[(~upper).astype(int) * 2 + (~outer).astype(int)]

    def contains(self, x, z, margin: float = 1.0):
        distance = np.hypot(np.asarray(x) - self.centre_x, np.asarray(z) - self.centre_z)
        return distance <= self.radius * margin


@dataclass(frozen=True)
class Geometry:
    breasts: dict[str, Breast]
    lumps: tuple[Lump, ...] = ()

    @classmethod
    def from_dict(cls, data: dict) -> "Geometry":
        breasts = {}
        for key, b in data["breasts"].items():
            breasts[key] = Breast(key, float(b["centre_x"]), float(b["centre_z"]), float(b["radius"]))
        lumps = []
        for l in data.get("lumps", []):
            lumps.append(Lump(int(l["lump_id"]), str(l["breast"]), float(l["x"]), float(l["z"]),
                              float(l["diameter_mm"]), float(l.get("depth_mm", 0.0))))
        return cls(breasts, tuple(lumps))

    @classmethod
    def default(cls) -> "Geometry":
        return cls.from_dict(config.DEFAULT_GEOMETRY)


@dataclass(frozen=True)
class Surface:
    """Skin height map of the model: height[i, j] at (x[i], z[j]), in mm."""
    x: np.ndarray
    z: np.ndarray
    height: np.ndarray
    body: np.ndarray | None = None      # True where the model is


@dataclass(frozen=True)
class Participant:
    participant_id: str
    experience_level: str = "unknown"     # "junior", "senior" or "unknown"
    job_title: str = ""
    years_of_practice: float | None = None


@dataclass
class Examination:
    """One recording. The samples use the standard column names from loader.py."""
    exam_id: str
    path: Path
    samples: pd.DataFrame
    participant: Participant
    exam_number: int | None = None
    mode: str = "unknown"                 # "patient", "teaching" or "unknown"

    @property
    def level(self) -> str:
        return self.participant.experience_level


@dataclass
class Dataset:
    folder: Path
    exams: list[Examination]
    geometry: Geometry
    surface: Surface | None = None
    problems: list[str] = field(default_factory=list)   # files that were skipped

    def exam(self, exam_id: str) -> Examination:
        for e in self.exams:
            if e.exam_id == exam_id:
                return e
        raise KeyError(exam_id)
