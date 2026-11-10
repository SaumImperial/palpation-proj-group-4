"""Cleaning a recording and splitting it into presses and per-breast phases."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config
from .model import Examination, Geometry

HANDS = (1, 2)


@dataclass(frozen=True)
class Press:
    t_start: float
    t_end: float
    peak_force: float
    x: float            # where the peak happened
    z: float
    breast: str         # "" if outside both breasts


@dataclass(frozen=True)
class Phase:
    breast: str
    t_start: float
    t_end: float


@dataclass
class Processed:
    """A cleaned recording. Time starts at 0.

    Extra columns: dt, contact1, contact2, contact, force (the harder-pressing
    finger), ax, az (where that finger is) and breast ("" when not on one).
    """
    samples: pd.DataFrame
    presses: list[Press]
    phases: list[Phase]
    n_glitches: int
    trimmed: bool

    @property
    def duration(self) -> float:
        t = self.samples["t"].to_numpy()
        return float(t[-1] - t[0]) if len(t) else 0.0


def remove_glitches(samples: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Drop rows where a finger position is outside the tracker's range."""
    columns = [f"{axis}{hand}" for hand in HANDS for axis in "xyz"]
    bad = (np.abs(samples[columns].to_numpy()) > config.POSITION_LIMIT_MM).any(axis=1)
    return samples.loc[~bad].reset_index(drop=True), int(bad.sum())


def contact_mask(force) -> np.ndarray:
    return np.asarray(force, float) > config.CONTACT_FORCE


def trim_non_contact(samples: pd.DataFrame) -> pd.DataFrame:
    """Cut the waiting time before the first touch and after the last one."""
    touching = contact_mask(samples["f1"]) | contact_mask(samples["f2"])
    if not touching.any():
        return samples
    t = samples["t"].to_numpy()
    first, last = t[touching][0], t[touching][-1]
    keep = (t >= first - config.TRIM_MARGIN_S) & (t <= last + config.TRIM_MARGIN_S)
    return samples.loc[keep].reset_index(drop=True)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) index pairs for each run of True. The end is not included."""
    edges = np.diff(np.concatenate([[0], mask.astype(int), [0]]))
    return list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))


def _breast_labels(x, z, geometry: Geometry) -> np.ndarray:
    labels = np.full(len(x), "", dtype=object)
    for key, breast in geometry.breasts.items():
        labels[breast.contains(x, z, config.BREAST_MARGIN)] = key
    return labels


def split_presses(samples: pd.DataFrame) -> list[Press]:
    """Each unbroken stretch of contact is one press."""
    t, dt = samples["t"].to_numpy(), samples["dt"].to_numpy()
    force = samples["force"].to_numpy()
    presses = []
    for a, b in _runs(samples["contact"].to_numpy()):
        if dt[a:b].sum() < config.PRESS_MIN_S:
            continue
        k = a + int(np.argmax(force[a:b]))
        presses.append(Press(float(t[a]), float(t[b - 1] + dt[b - 1]), float(force[k]),
                             float(samples["ax"].iat[k]), float(samples["az"].iat[k]),
                             str(samples["breast"].iat[k])))
    return presses


def split_phases(samples: pd.DataFrame) -> list[Phase]:
    """Stretches of the exam spent on one breast. Brief strays are ignored."""
    on = samples.loc[samples["contact"] & (samples["breast"] != ""), ["t", "breast"]]
    if on.empty:
        return []
    t, label = on["t"].to_numpy(), on["breast"].to_numpy()
    cuts = np.flatnonzero(label[1:] != label[:-1]) + 1
    starts = np.concatenate([[0], cuts])
    ends = np.concatenate([cuts, [len(label)]])
    visits = [Phase(str(label[a]), float(t[a]), float(t[b - 1])) for a, b in zip(starts, ends)]

    # drop short visits, then join neighbours on the same breast
    phases: list[Phase] = []
    for p in visits:
        if p.t_end - p.t_start < config.PHASE_MIN_S:
            continue
        if phases and phases[-1].breast == p.breast:
            phases[-1] = Phase(p.breast, phases[-1].t_start, p.t_end)
        else:
            phases.append(p)
    return phases


def force_level(force: float) -> str:
    """'none', 'light', 'medium' or 'deep' for one force value."""
    if force <= config.CONTACT_FORCE:
        return "none"
    if force < config.LIGHT_MAX_FORCE:
        return "light"
    if force < config.MEDIUM_MAX_FORCE:
        return "medium"
    return "deep"


def process(exam: Examination, geometry: Geometry, trim: bool = False) -> Processed:
    """Clean one examination and add the columns the rest of the backend uses."""
    df, n_glitches = remove_glitches(exam.samples)
    if trim:
        df = trim_non_contact(df)
    df = df.copy()
    t = df["t"].to_numpy(float)
    t = t - t[0]
    df["t"] = t

    # time each row stands for, capped so a gap left by a glitch is not counted twice
    step = np.diff(t)
    typical = float(np.median(step)) if len(step) else 1.0 / config.SAMPLE_RATE_HZ
    df["dt"] = np.minimum(np.concatenate([step, [typical]]), 3 * typical)

    df["contact1"] = contact_mask(df["f1"])
    df["contact2"] = contact_mask(df["f2"])
    df["contact"] = df["contact1"] | df["contact2"]

    # the finger pressing harder is treated as the active one
    right_leads = df["f2"].to_numpy() > df["f1"].to_numpy()
    df["force"] = np.where(right_leads, df["f2"], df["f1"])
    df["ax"] = np.where(right_leads, df["x2"], df["x1"])
    df["az"] = np.where(right_leads, df["z2"], df["z1"])

    df["breast"] = _breast_labels(df["ax"].to_numpy(), df["az"].to_numpy(), geometry)

    return Processed(df, split_presses(df), split_phases(df), n_glitches, trim)
