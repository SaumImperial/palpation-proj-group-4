"""Cleaning a recording before it is shown or analysed."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config
from .model import Examination

HANDS = (1, 2)


@dataclass
class Processed:
    """A cleaned recording. Time starts at 0.

    Extra columns: dt, contact1, contact2, contact, force (the harder-pressing
    finger) and ax, az (where that finger is).
    """
    samples: pd.DataFrame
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


def force_level(force: float) -> str:
    """'none', 'light', 'medium' or 'deep' for one force value."""
    if force <= config.CONTACT_FORCE:
        return "none"
    if force < config.LIGHT_MAX_FORCE:
        return "light"
    if force < config.MEDIUM_MAX_FORCE:
        return "medium"
    return "deep"


def process(exam: Examination, trim: bool = False) -> Processed:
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

    return Processed(df, n_glitches, trim)
