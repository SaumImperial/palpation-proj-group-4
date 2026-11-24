"""Module B: signal processing. Provisional baseline so the API can serve real sessions now.

Everything here is deliberately simple and is expected to be replaced by the
owner of ``feature/processing``. Only ``Session`` getters are used.
"""

from __future__ import annotations

import numpy as np

from .data.models import Session

CONTACT_THRESHOLD_FRACTION = 0.1  # of the session's peak reading, per sensor
FORCE_GLITCH_N = 5.0  # the lab's own impulse threshold (readme in Data.zip)
# Tracker positions beyond this are sensor noise (a known spike at y = 300 mm);
# the same cut the previous analysis used (Ding 2023). The model spans about
# -170..180 mm in x and z and 0..175 mm in y.
POSITION_LIMIT_MM = 300.0


def valid_position_mask(session: Session, finger: int) -> np.ndarray:
    """``[n_frames]`` bool: every coordinate of this finger within ``POSITION_LIMIT_MM``."""
    return (np.abs(session.finger_positions[:, finger, :]) <= POSITION_LIMIT_MM).all(axis=1)


def clean_positions(session: Session, finger: int) -> tuple[np.ndarray, int]:
    """Positions ``[n_frames, 3]`` with noise frames replaced by the last valid one.

    Leading noise frames take the first valid position. Returns the cleaned
    array and the number of frames replaced.
    """
    pos = np.array(session.finger_positions[:, finger, :], dtype=np.float64)
    ok = valid_position_mask(session, finger)
    n_bad = int((~ok).sum())
    if n_bad and ok.any():
        idx = np.where(ok, np.arange(len(ok)), 0)
        np.maximum.accumulate(idx, out=idx)
        first = int(np.argmax(ok))
        idx[idx < first] = first
        pos = pos[idx]
    return pos, n_bad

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


SITE_MERGE_GAP_S = 0.3  # contact interrupted for less than this stays one press
SITE_SAME_PLACE_MM = 12.0  # presses closer than this within SITE_SAME_PLACE_S are one site
SITE_SAME_PLACE_S = 1.5
SITE_MIN_DURATION_S = 0.12


def strokes(session: Session, finger: int) -> list[tuple[int, int]]:
    """Contiguous runs of contact ``(start_frame, end_frame)`` (end inclusive) for one finger.

    Contact is force at or above the first pressure band; interruptions
    shorter than ``SITE_MERGE_GAP_S`` are bridged.
    """
    f = finger_force(session, finger)
    t = session.timestamps
    contact = f >= PRESSURE_BANDS_N[0][1]
    runs: list[list[int]] = []
    start = None
    for i, c in enumerate(contact):
        if c and start is None:
            start = i
        elif not c and start is not None:
            runs.append([start, i - 1])
            start = None
    if start is not None:
        runs.append([start, len(contact) - 1])
    merged: list[list[int]] = []
    for r in runs:
        if merged and t[r[0]] - t[merged[-1][1]] < SITE_MERGE_GAP_S:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return [(a, b) for a, b in merged]


def palpation_sites(session: Session, finger: int) -> list[dict]:
    """Press events of one finger in time order: the examiner's search pattern.

    Each site is a stroke (see :func:`strokes`) with its force-weighted centroid,
    timing, peak and mean force and the band of the peak. Consecutive strokes
    at the same place (within ``SITE_SAME_PLACE_MM`` and ``SITE_SAME_PLACE_S``,
    e.g. light / medium / deep circles at one spot) are merged into one site.
    """
    f = finger_force(session, finger)
    t = session.timestamps - session.timestamps[0]
    pos, _ = clean_positions(session, finger)
    sites: list[dict] = []
    for a, b in strokes(session, finger):
        w = f[a : b + 1]
        if w.sum() <= 0 or t[b] - t[a] < SITE_MIN_DURATION_S:
            continue
        c = (pos[a : b + 1] * w[:, None]).sum(axis=0) / w.sum()
        site = {
            "t_start": float(t[a]),
            "t_end": float(t[b]),
            "x_mm": float(c[0]),
            "y_mm": float(c[1]),
            "z_mm": float(c[2]),
            "peak_force_n": float(w.max()),
            "mean_force_n": float(w.mean()),
            "_n": int(b - a + 1),
        }
        if sites:
            prev = sites[-1]
            d = np.hypot(prev["x_mm"] - site["x_mm"], prev["z_mm"] - site["z_mm"])
            if d < SITE_SAME_PLACE_MM and site["t_start"] - prev["t_end"] < SITE_SAME_PLACE_S:
                n = prev["_n"] + site["_n"]
                for k in ("x_mm", "y_mm", "z_mm"):
                    prev[k] = (prev[k] * prev["_n"] + site[k] * site["_n"]) / n
                prev["mean_force_n"] = (prev["mean_force_n"] * prev["_n"] + site["mean_force_n"] * site["_n"]) / n
                prev["peak_force_n"] = max(prev["peak_force_n"], site["peak_force_n"])
                prev["t_end"] = site["t_end"]
                prev["_n"] = n
                continue
        sites.append(site)
    out = []
    for i, s in enumerate(sites):
        s.pop("_n")
        s["index"] = i + 1
        s["duration_s"] = s["t_end"] - s["t_start"]
        s["band"] = pressure_band(s["peak_force_n"])
        out.append(s)
    return out


def pressure_band(force_n: float) -> str | None:
    """Name of the band a force falls in, or None when below contact."""
    for name, low, high in PRESSURE_BANDS_N:
        if force_n >= low and (high is None or force_n < high):
            return name
    return None


def finger_force(session: Session, finger: int, mask_invalid_positions: bool = True) -> np.ndarray:
    """Force of one finger (0 left, 1 right) with impulsive glitches clipped.

    Values above ``FORCE_GLITCH_N`` are replaced by the previous valid sample,
    mirroring the lab's "high force filtered" export. Negative values (sensor
    offset) are clipped to zero. Frames whose tracked position is noise (see
    :func:`valid_position_mask`) are set to zero force, so no downstream
    contact, site or band statistic is built on a bogus location.
    """
    f = np.array(session.finger_forces[:, finger], dtype=np.float64)
    if mask_invalid_positions and session.finger_positions is not None:
        f[~valid_position_mask(session, finger)] = 0.0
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
