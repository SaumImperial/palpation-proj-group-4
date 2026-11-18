"""Typed data model for module A (data layer).

Every class keeps its state in private attributes and exposes it through
read-only properties. Array properties return read-only NumPy views, so a
downstream module cannot mutate a session by accident.

Array conventions (``n_frames`` = number of samples in time):

* ``timestamps``          -> ``[n_frames]`` seconds from session start
* ``readings``            -> ``[n_frames, n_sensors]`` pressure pad, one column per sensor
* ``finger_positions``    -> ``[n_frames, n_fingers, 3]`` mm, trakSTAR frame
* ``finger_orientations`` -> ``[n_frames, n_fingers, 4]`` unit quaternion
* ``finger_forces``       -> ``[n_frames, n_fingers]`` newtons (FingerTPS)

``n_fingers`` is 2: index 0 is the left index finger, index 1 the right (see
``FINGER_NAMES``). Sessions recorded before the pressure pad was added have
``readings`` set to ``None``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date as _date
from pathlib import Path
from typing import Any, Sequence

import numpy as np

FINGER_NAMES: tuple[str, ...] = ("left_index", "right_index")
N_FINGERS = len(FINGER_NAMES)

# Model geometry in the trakSTAR frame (mm): y points up out of the model, the
# top view has z running right and x running down (lab readme and Coordinate.PNG).
NAVEL_MM: tuple[float, float, float] = (174.5, 56.4, -16.4)


def _readonly(array: np.ndarray, dtype: Any = np.float64) -> np.ndarray:
    """Copy ``array`` to a contiguous read-only array of ``dtype``."""
    out = np.ascontiguousarray(np.asarray(array, dtype=dtype)).copy()
    out.setflags(write=False)
    return out


class Participant:
    """A person who performed one or more palpation sessions."""

    __slots__ = ("_id", "_role", "_experience_level")

    def __init__(self, id: str, role: str, experience_level: str) -> None:
        if not id:
            raise ValueError("Participant id must not be empty")
        self._id = str(id)
        self._role = str(role)
        self._experience_level = str(experience_level)

    @property
    def id(self) -> str:
        return self._id

    @property
    def role(self) -> str:
        """Free-text role from metadata.csv, e.g. 'student' or 'clinician'."""
        return self._role

    @property
    def experience_level(self) -> str:
        """Free-text level from metadata.csv, e.g. 'novice' or 'expert'."""
        return self._experience_level

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Participant):
            return NotImplemented
        return (self._id, self._role, self._experience_level) == (
            other._id,
            other._role,
            other._experience_level,
        )

    def __hash__(self) -> int:
        return hash((self._id, self._role, self._experience_level))

    def __repr__(self) -> str:
        return f"Participant(id={self._id!r}, role={self._role!r}, experience_level={self._experience_level!r})"


class Lump:
    """A simulated lump embedded in the breast model (from data/lumps.csv)."""

    __slots__ = ("_id", "_position", "_radius")

    def __init__(self, id: str, position: Sequence[float], radius: float) -> None:
        pos = tuple(float(v) for v in position)
        if len(pos) != 3:
            raise ValueError("Lump position must have exactly 3 coordinates (x, y, z)")
        if radius <= 0:
            raise ValueError("Lump radius must be positive")
        self._id = str(id)
        self._position = pos
        self._radius = float(radius)

    @property
    def id(self) -> str:
        return self._id

    @property
    def position(self) -> tuple[float, float, float]:
        """Centre (x, y, z) in mm, same frame as the finger positions."""
        return self._position

    @property
    def radius(self) -> float:
        """Radius in mm."""
        return self._radius

    def __repr__(self) -> str:
        return f"Lump(id={self._id!r}, position={self._position!r}, radius={self._radius!r})"


class SensorLayout(ABC):
    """Where each pressure sensor sits and which sensors are adjacent.

    ``sensor_id`` is the column index of that sensor in ``Session.readings``.
    """

    @property
    @abstractmethod
    def n_sensors(self) -> int:
        """Number of sensors, equal to ``Session.n_sensors``."""

    @abstractmethod
    def positions(self) -> np.ndarray:
        """Return a read-only ``[n_sensors, 3]`` array of (x, y, z) coordinates."""

    @abstractmethod
    def neighbours(self, sensor_id: int) -> tuple[int, ...]:
        """Return the ids of the sensors adjacent to ``sensor_id``."""

    def _check_id(self, sensor_id: int) -> int:
        sid = int(sensor_id)
        if not 0 <= sid < self.n_sensors:
            raise IndexError(f"sensor_id {sensor_id} out of range 0..{self.n_sensors - 1}")
        return sid


class LayoutV1(SensorLayout):
    """The 44 x 52 pressure pad of the SiMMS breast model.

    ``sensor_id = row * 52 + col`` follows the column order of the raw CSV
    files (the 2288 pad columns come after the 17 tracker columns).
    Neighbours are the 4-connected grid neighbours.

    Until the pad's physical pitch and placement on the model are measured, the
    default positions are grid units: ``x = col``, ``y = row``, ``z = 0``.
    ``data/layout_v1.csv`` (``sensor_id,x,y,z``) overrides them via
    :meth:`from_csv`.
    """

    N_ROWS = 44
    N_COLS = 52

    def __init__(self, positions: np.ndarray | None = None) -> None:
        n = self.N_ROWS * self.N_COLS
        if positions is None:
            rows, cols = np.divmod(np.arange(n), self.N_COLS)
            positions = np.stack([cols, rows, np.zeros(n)], axis=1).astype(np.float64)
        positions = np.asarray(positions, dtype=np.float64)
        if positions.shape != (n, 3):
            raise ValueError(f"LayoutV1 positions must have shape ({n}, 3), got {positions.shape}")
        self._positions = _readonly(positions)

    @classmethod
    def from_csv(cls, path: str | Path) -> "LayoutV1":
        """Build the layout from a ``sensor_id,x,y,z`` CSV with one row per sensor."""
        import pandas as pd

        df = pd.read_csv(path)
        expected = {"sensor_id", "x", "y", "z"}
        if not expected.issubset(df.columns):
            raise ValueError(f"{path}: expected columns {sorted(expected)}, got {list(df.columns)}")
        n = cls.N_ROWS * cls.N_COLS
        ids = df["sensor_id"].to_numpy()
        if len(df) != n or not np.array_equal(np.sort(ids), np.arange(n)):
            raise ValueError(f"{path}: expected sensor_id 0..{n - 1} exactly once each")
        df = df.sort_values("sensor_id")
        return cls(df[["x", "y", "z"]].to_numpy())

    @property
    def n_sensors(self) -> int:
        return self.N_ROWS * self.N_COLS

    def positions(self) -> np.ndarray:
        return self._positions

    def row_col(self, sensor_id: int) -> tuple[int, int]:
        """Grid coordinates (row, col) of a sensor."""
        sid = self._check_id(sensor_id)
        return divmod(sid, self.N_COLS)

    def sensor_id(self, row: int, col: int) -> int:
        """Inverse of :meth:`row_col`."""
        if not (0 <= row < self.N_ROWS and 0 <= col < self.N_COLS):
            raise IndexError(f"(row={row}, col={col}) outside the {self.N_ROWS}x{self.N_COLS} grid")
        return row * self.N_COLS + col

    def neighbours(self, sensor_id: int) -> tuple[int, ...]:
        row, col = self.row_col(sensor_id)
        out: list[int] = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            r, c = row + dr, col + dc
            if 0 <= r < self.N_ROWS and 0 <= c < self.N_COLS:
                out.append(self.sensor_id(r, c))
        return tuple(out)


class Session:
    """One palpation recording, validated and typed.

    Modules B, C and D only ever receive data through this class. Module B
    attaches its output with :meth:`set_strokes`; module C with
    :meth:`set_features`. Nothing else is writable after construction.
    """

    def __init__(
        self,
        id: str,
        participant: Participant,
        date: _date | None,
        sample_rate_hz: float,
        readings: np.ndarray | None,
        timestamps: np.ndarray,
        finger_positions: np.ndarray | None = None,
        finger_orientations: np.ndarray | None = None,
        finger_forces: np.ndarray | None = None,
        strokes: Sequence[Any] | None = None,
        features: dict[str, Any] | None = None,
        layout: SensorLayout | None = None,
        source_file: str | Path | None = None,
    ) -> None:
        if not id:
            raise ValueError("Session id must not be empty")
        if not isinstance(participant, Participant):
            raise TypeError("participant must be a Participant")
        if date is not None and not isinstance(date, _date):
            raise TypeError("date must be a datetime.date or None")
        if sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz must be positive")

        ts = _readonly(timestamps)
        if ts.ndim != 1 or ts.size == 0:
            raise ValueError("timestamps must be a non-empty 1-D array")
        if np.any(np.diff(ts) < 0):
            raise ValueError("timestamps must be non-decreasing")
        n_frames = ts.shape[0]

        rd: np.ndarray | None = None
        if readings is not None:
            rd = _readonly(readings)
            if rd.ndim != 2 or rd.shape[0] != n_frames:
                raise ValueError(f"readings must have shape [n_frames={n_frames}, n_sensors], got {rd.shape}")
            if layout is not None and layout.n_sensors != rd.shape[1]:
                raise ValueError(f"layout has {layout.n_sensors} sensors but readings has {rd.shape[1]} columns")

        fp = fo = ff = None
        if finger_positions is not None:
            fp = _readonly(finger_positions)
            if fp.shape != (n_frames, N_FINGERS, 3):
                raise ValueError(f"finger_positions must have shape ({n_frames}, {N_FINGERS}, 3), got {fp.shape}")
        if finger_orientations is not None:
            fo = _readonly(finger_orientations)
            if fo.shape != (n_frames, N_FINGERS, 4):
                raise ValueError(f"finger_orientations must have shape ({n_frames}, {N_FINGERS}, 4), got {fo.shape}")
        if finger_forces is not None:
            ff = _readonly(finger_forces)
            if ff.shape != (n_frames, N_FINGERS):
                raise ValueError(f"finger_forces must have shape ({n_frames}, {N_FINGERS}), got {ff.shape}")

        self._id = str(id)
        self._participant = participant
        self._date = date
        self._sample_rate_hz = float(sample_rate_hz)
        self._readings = rd
        self._timestamps = ts
        self._finger_positions = fp
        self._finger_orientations = fo
        self._finger_forces = ff
        self._strokes: tuple[Any, ...] | None = tuple(strokes) if strokes is not None else None
        self._features: dict[str, Any] | None = dict(features) if features is not None else None
        self._layout = layout
        self._source_file = str(source_file) if source_file is not None else None

    # -- identity -----------------------------------------------------------
    @property
    def id(self) -> str:
        return self._id

    @property
    def participant(self) -> Participant:
        return self._participant

    @property
    def date(self) -> _date | None:
        """Recording date, None when neither the filename nor metadata gives one."""
        return self._date

    @property
    def sample_rate_hz(self) -> float:
        return self._sample_rate_hz

    @property
    def source_file(self) -> str | None:
        """Path of the raw file this session was parsed from, if known."""
        return self._source_file

    # -- shapes -------------------------------------------------------------
    @property
    def n_frames(self) -> int:
        return int(self._timestamps.shape[0])

    @property
    def n_sensors(self) -> int:
        """Number of pressure pad sensors, 0 when the session has no pad data."""
        return 0 if self._readings is None else int(self._readings.shape[1])

    @property
    def duration_s(self) -> float:
        return float(self._timestamps[-1] - self._timestamps[0])

    @property
    def has_pressure_pad(self) -> bool:
        return self._readings is not None

    @property
    def has_finger_tracking(self) -> bool:
        return self._finger_positions is not None

    # -- arrays (read-only views) -------------------------------------------
    @property
    def timestamps(self) -> np.ndarray:
        return self._timestamps

    @property
    def readings(self) -> np.ndarray | None:
        return self._readings

    @property
    def finger_positions(self) -> np.ndarray | None:
        return self._finger_positions

    @property
    def finger_orientations(self) -> np.ndarray | None:
        return self._finger_orientations

    @property
    def finger_forces(self) -> np.ndarray | None:
        return self._finger_forces

    @property
    def layout(self) -> SensorLayout | None:
        return self._layout

    # -- downstream outputs -------------------------------------------------
    @property
    def strokes(self) -> tuple[Any, ...] | None:
        """Output of module B (processing); None until attached."""
        return self._strokes

    @property
    def features(self) -> dict[str, Any] | None:
        """Output of module C (analysis); None until attached."""
        return self._features

    def set_strokes(self, strokes: Sequence[Any]) -> None:
        """Attach the stroke segmentation produced by module B."""
        self._strokes = tuple(strokes)

    def set_features(self, features: dict[str, Any]) -> None:
        """Attach the per-session feature vector produced by module C."""
        self._features = dict(features)

    def __repr__(self) -> str:
        return (
            f"Session(id={self._id!r}, participant={self._participant.id!r}, date={self._date}, "
            f"n_frames={self.n_frames}, n_sensors={self.n_sensors}, sample_rate_hz={self._sample_rate_hz})"
        )
