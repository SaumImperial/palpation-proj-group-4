"""Provisional baseline for module B, so the API can serve real sessions now.

Everything here is deliberately simple and is expected to be replaced by the
owner of ``feature/processing``. Only ``Session`` getters are used.
"""

from __future__ import annotations

import numpy as np

from ..data.models import Session

CONTACT_THRESHOLD_FRACTION = 0.1  # of the session's peak reading, per sensor
FORCE_GLITCH_N = 5.0  # the lab's own impulse threshold (readme in Data.zip)

# Finger-force bands used across the app (light / medium / deep, as clinical
# breast-exam trainers report them). Provisional edges in newtons chosen from
# the distribution of the glitch-clipped FingerTPS forces; below the first
# edge the finger is not in contact. Replace with calibrated values when the
# lab provides them.
PRESSURE_BANDS_N: tuple[tuple[str, float, float | None], ...] = (
    ("light", 0.5, 1.5),
    ("medium", 1.5, 3.0),
    ("deep", 3.0, None),
)


def pressure_band(force_n: float) -> str | None:
    """Name of the band a force falls in, or None when below contact."""
    for name, low, high in PRESSURE_BANDS_N:
        if force_n >= low and (high is None or force_n < high):
            return name
    return None


def finger_force(session: Session, finger: int) -> np.ndarray:
    """Force of one finger (0 left, 1 right) with impulsive glitches clipped.

    Values above ``FORCE_GLITCH_N`` are replaced by the previous valid sample,
    mirroring the lab's "high force filtered" export. Negative values (sensor
    offset) are clipped to zero.
    """
    f = np.array(session.finger_forces[:, finger], dtype=np.float64)
    bad = f > FORCE_GLITCH_N
    if bad.any():
        idx = np.where(~bad, np.arange(f.size), 0)
        np.maximum.accumulate(idx, out=idx)
        f = f[idx]
        f[bad & (idx == 0)] = 0.0
    return np.clip(f, 0.0, None)


def pad_total(session: Session) -> np.ndarray:
    """Sum of all pad sensors per frame ``[n_frames]``; zeros without a pad."""
    if session.readings is None:
        return np.zeros(session.n_frames)
    return session.readings.sum(axis=1)


def pressure_map(session: Session) -> tuple[np.ndarray, np.ndarray]:
    """Mean and peak reading per sensor, each ``[n_sensors]``."""
    if session.readings is None:
        raise ValueError(f"{session.id}: no pressure pad data")
    return session.readings.mean(axis=0), session.readings.max(axis=0)


def contact_mask(session: Session) -> np.ndarray:
    """``[n_frames, n_sensors]`` bool: sensor pressed above its resting level.

    Most pad sensors sit on a non-zero resting offset (the model's own weight),
    so each sensor's median over the session is subtracted first and contact
    is a rise above ``CONTACT_THRESHOLD_FRACTION`` of the largest such rise.
    """
    if session.readings is None:
        raise ValueError(f"{session.id}: no pressure pad data")
    rise = session.readings - np.median(session.readings, axis=0)
    peak = float(rise.max())
    if peak <= 0:
        return np.zeros(session.readings.shape, dtype=bool)
    return rise > CONTACT_THRESHOLD_FRACTION * peak


def pressure_rise(session: Session) -> np.ndarray:
    """``[n_frames, n_sensors]`` reading above each sensor's resting median, clipped at 0."""
    if session.readings is None:
        raise ValueError(f"{session.id}: no pressure pad data")
    return np.clip(session.readings - np.median(session.readings, axis=0), 0.0, None)


def coverage(session: Session) -> np.ndarray:
    """Fraction of frames each sensor was in contact, ``[n_sensors]`` in [0, 1]."""
    return contact_mask(session).mean(axis=0)
