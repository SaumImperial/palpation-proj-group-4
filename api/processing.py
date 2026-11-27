"""Module B (signal processing): Cleaning a recording and splitting it into presses and per-breast phases."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config
from .data.models import Examination, Geometry, PadRecording

HANDS = (1, 2)


@dataclass(frozen=True)
class Press:
    t_start: float
    t_end: float
    peak_force: float
    x: float            # where the peak happened
    z: float
    breast: str         # "" if outside both breasts
    y: float = 0.0      # height at the peak (for the 3D view)
    t_peak: float = 0.0
    hand: int = 1       # 1 = left index finger, 2 = right (the harder-pressing one at the peak)


@dataclass(frozen=True)
class Phase:
    breast: str
    t_start: float
    t_end: float


@dataclass
class Processed:
    """A cleaned recording. Time starts at 0. Extra columns:
    t_raw (time in the original file), dt, contact1, contact2, contact,
    force (the harder-pressing finger), ax, az (that finger's position),
    breast ("" when not on a breast)."""
    samples: pd.DataFrame
    presses: list[Press]
    phases: list[Phase]
    n_glitches: int
    trimmed: bool
    n_spikes: int = 0                      # rows dropped because a force reading was a spike
    force_offset: tuple[float, float] = (0.0, 0.0)   # resting force removed from each finger

    @property
    def duration(self) -> float:
        t = self.samples["t"].to_numpy()
        return float(t[-1] - t[0]) if len(t) else 0.0


def remove_glitches(samples: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Drop rows where any finger coordinate is outside the tracker's valid range."""
    pos = samples[[f"{a}{h}" for h in HANDS for a in "xyz"]].to_numpy()
    bad = (np.abs(pos) > config.POSITION_LIMIT_MM).any(axis=1)
    return samples.loc[~bad].reset_index(drop=True), int(bad.sum())


def _resting_force(t: np.ndarray, f: np.ndarray) -> float:
    """Resting reading of one finger in a raw file.

    Normally the middle value of the quiet start. Some sensors re-zero a few seconds in;
    then the most common value of the whole recording sits well below the start, and that is used."""
    calm = np.abs(f) < config.FORCE_SPIKE_N
    start = f[calm & (t <= t[0] + config.FORCE_ZERO_S)]
    rest = float(np.median(start)) if len(start) else 0.0
    values = f[calm]
    if len(values):
        counts, edges = np.histogram(values, bins=np.arange(values.min(), values.max() + 0.04, 0.02))
        usual = float(edges[np.argmax(counts)] + 0.01)
        if usual < rest - config.FORCE_REZERO_JUMP_N:
            rest = usual
    return rest


def zero_force(samples: pd.DataFrame) -> tuple[pd.DataFrame, tuple[float, float]]:
    """Raw files: subtract each finger's resting reading so that no contact reads as 0 N."""
    t = samples["t"].to_numpy()
    out = samples.copy()
    offsets = []
    for h in HANDS:
        offset = _resting_force(t, out[f"f{h}"].to_numpy())
        out[f"f{h}"] = out[f"f{h}"] - offset
        offsets.append(offset)
    return out, (offsets[0], offsets[1])


def remove_spikes(samples: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Drop rows where a finger reads more than FORCE_SPIKE_N, plus their neighbours: sensor spikes, not presses."""
    spike = (samples[[f"f{h}" for h in HANDS]].to_numpy() > config.FORCE_SPIKE_N).any(axis=1)
    bad = spike.copy()
    for k in range(1, config.FORCE_SPIKE_NEIGHBOURS + 1):
        bad[k:] |= spike[:-k]
        bad[:-k] |= spike[k:]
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
    """(start, end_exclusive) index pairs for each run of True."""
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
        hand = 2 if samples["f2"].iat[k] > samples["f1"].iat[k] else 1
        presses.append(Press(float(t[a]), float(t[b - 1] + dt[b - 1]), float(force[k]),
                             float(samples["ax"].iat[k]), float(samples["az"].iat[k]),
                             str(samples["breast"].iat[k]), float(samples[f"y{hand}"].iat[k]), float(t[k]), hand))
    return presses


def split_phases(samples: pd.DataFrame) -> list[Phase]:
    """Stretches of the exam spent on one breast. Brief strays are ignored."""
    on = samples.loc[samples["contact"] & (samples["breast"] != ""), ["t", "breast"]]
    if on.empty:
        return []
    t, lab = on["t"].to_numpy(), on["breast"].to_numpy()
    cuts = np.flatnonzero(lab[1:] != lab[:-1]) + 1
    starts, ends = np.concatenate([[0], cuts]), np.concatenate([cuts, [len(lab)]])
    raw = [Phase(str(lab[a]), float(t[a]), float(t[b - 1])) for a, b in zip(starts, ends)]
    long = [p for p in raw if p.t_end - p.t_start >= config.PHASE_MIN_S]
    merged: list[Phase] = []
    for p in long:
        if merged and merged[-1].breast == p.breast:
            merged[-1] = Phase(p.breast, merged[-1].t_start, p.t_end)
        else:
            merged.append(p)
    return merged


def process(exam: Examination, geometry: Geometry, trim: bool = False) -> Processed:
    """Full pipeline for one examination."""
    df, offsets = (exam.samples, (0.0, 0.0)) if exam.force_zeroed else zero_force(exam.samples)
    df, n_glitches = remove_glitches(df)
    df, n_spikes = remove_spikes(df)
    if trim:
        df = trim_non_contact(df)
    df = df.copy()
    t = df["t"].to_numpy(float)
    df["t_raw"] = t
    t = t - t[0] if len(t) else t
    df["t"] = t

    # time each row stands for; capped so a gap left by a glitch does not count double
    step = np.diff(t)
    typical = float(np.median(step)) if len(step) else 1.0 / config.SAMPLE_RATE_HZ
    df["dt"] = np.minimum(np.concatenate([step, [typical]]), 3 * typical) if len(t) else []

    df["contact1"] = contact_mask(df["f1"])
    df["contact2"] = contact_mask(df["f2"])
    df["contact"] = df["contact1"] | df["contact2"]
    lead2 = df["f2"].to_numpy() > df["f1"].to_numpy()
    df["force"] = np.where(lead2, df["f2"], df["f1"])
    df["ax"] = np.where(lead2, df["x2"], df["x1"])
    df["az"] = np.where(lead2, df["z2"], df["z1"])
    df["breast"] = _breast_labels(df["ax"].to_numpy(), df["az"].to_numpy(), geometry)

    return Processed(df, split_presses(df), split_phases(df), n_glitches, trim, n_spikes, offsets)


def force_level(force: float) -> str:
    """'none', 'light', 'medium' or 'deep' for one force value."""
    if force <= config.CONTACT_FORCE:
        return "none"
    if force < config.LIGHT_MAX_FORCE:
        return "light"
    return "medium" if force < config.MEDIUM_MAX_FORCE else "deep"


# pressure pad under the model
@dataclass
class PadProcessed:
    """Pad frames with the resting footprint removed, one frame per cleaned sample."""
    frames: np.ndarray          # [sample, row, col], rise above the resting level
    baseline: np.ndarray        # resting footprint of the model on the pad
    total: np.ndarray           # summed rise per sample
    contact: np.ndarray         # True where the pad feels a press
    pressure_map: np.ndarray    # rise x seconds, per sensor
    contact_map: np.ndarray     # seconds pressed, per sensor
    peak_map: np.ndarray        # highest rise, per sensor
    n_missing: int = 0


def pad_baseline(pad: PadRecording) -> np.ndarray:
    """Resting footprint of the model: a low percentile of each sensor over the whole recording.

    Each cell is pressed only a small part of the time, so this is its resting level even
    in files whose quiet start was cut off."""
    return np.percentile(pad.frames, config.PAD_BASELINE_PERCENTILE, axis=0).astype(np.float32)


def _smooth_in_time(frames: np.ndarray, n: int) -> np.ndarray:
    """Running mean over n frames (the ends reuse the first and last frame)."""
    if n <= 1 or len(frames) < n:
        return frames
    lead = n // 2
    padded = np.concatenate([np.repeat(frames[:1], lead, 0), frames, np.repeat(frames[-1:], n - 1 - lead, 0)])
    total = np.cumsum(np.concatenate([np.zeros_like(padded[:1]), padded]), axis=0)
    return (total[n:] - total[:-n]) / n


def process_pad(pad: PadRecording, samples: pd.DataFrame) -> PadProcessed:
    """Remove the baseline, filter noise and line the frames up with the cleaned samples."""
    baseline = pad_baseline(pad)
    rise = _smooth_in_time(pad.frames.astype(np.float32) - baseline.astype(np.float32), config.PAD_SMOOTH_FRAMES)
    rise[rise < config.PAD_NOISE_FLOOR] = 0.0

    # nearest pad frame for every cleaned sample
    t = samples["t_raw"].to_numpy()
    after = np.clip(np.searchsorted(pad.time, t), 1, len(pad.time) - 1)
    nearest = np.where(t - pad.time[after - 1] <= pad.time[after] - t, after - 1, after)
    frames = rise[nearest].astype(np.float32)

    dt = samples["dt"].to_numpy(np.float32)[:, None, None]
    return PadProcessed(
        frames=frames, baseline=baseline,
        total=frames.reshape(len(frames), -1).sum(axis=1).astype(float),
        contact=frames.reshape(len(frames), -1).max(axis=1) >= config.PAD_CONTACT_PEAK,
        pressure_map=(frames * dt).sum(axis=0), contact_map=((frames > 0) * dt).sum(axis=0),
        peak_map=frames.max(axis=0).astype(float), n_missing=pad.n_missing)
