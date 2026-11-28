"""Checks against the video transcripts.

1. Side switches: does the app's own split into right and left breast phases happen when the examiner said
   they were switching side?
2. Lump reports: in the seconds before an examiner said they felt a lump, were their fingers doing anything
   unusual (staying in one spot, slowing down, pressing harder, going back over the same spot)? Each signal is
   compared with random moments from the same examination (a permutation test).

Run from the repository folder (venv active):  python -m api.ml.transcript_check
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config
from ..analysis.styles import exam_events
from ..processing import Processed

SIGNALS = {
    "stays in one spot": "spread",
    "moves slowly": "speed",
    "presses harder": "force",
    "goes back over the same spot": "revisit",
}


def _signals(s: pd.DataFrame) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Each signal ranked 0..1 within the examination's own contact time (1 = most of it)."""
    x, z, f, t = s["ax"].to_numpy(), s["az"].to_numpy(), s["force"].to_numpy(), s["t"].to_numpy()
    on = s["contact"].to_numpy() & (s["breast"].to_numpy() != "")
    step = np.r_[0.0, np.hypot(np.diff(x), np.diff(z))]
    step[step > config.MAX_STEP_MM] = 0.0
    w = config.STEADY_WINDOW_ROWS
    spread = np.hypot(pd.Series(x).rolling(2 * w, center=True, min_periods=3).std(),
                      pd.Series(z).rolling(2 * w, center=True, min_periods=3).std()).to_numpy()
    speed = pd.Series(step).rolling(w, center=True, min_periods=1).mean().to_numpy()
    revisit = np.zeros(len(t))
    for i in np.flatnonzero(on):
        past = on & (t < t[i] - 3) & (t > t[i] - 40)
        if past.any():
            revisit[i] = float((np.hypot(x[past] - x[i], z[past] - z[i]) < 2 * config.FINGER_RADIUS_MM).mean())
    raw = {"spread": -spread, "speed": -speed, "force": f, "revisit": revisit}
    ranked = {k: pd.Series(np.where(on, v, np.nan)).rank(pct=True).to_numpy() for k, v in raw.items()}
    return ranked, on


def transcript_check(procs: dict[str, Processed], events: dict[str, list[dict]], shuffles: int = 1000,
                     before: float = config.CHECK_BEFORE_S, after: float = config.CHECK_AFTER_S, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    switch_errors, observed, random_draws = [], {k: [] for k in SIGNALS.values()}, {k: [] for k in SIGNALS.values()}
    sessions = 0
    for eid, evs in events.items():
        proc = procs.get(eid)
        if proc is None:
            continue
        s = proc.samples
        mine = exam_events(evs, s)
        sessions += 1
        starts = [p.t_start for p in proc.phases[1:]]
        for e in mine:
            if e["kind"] == "side_switch" and starts:
                switch_errors.append(min(abs(e["time"] - t) for t in starts))
        lumps = [e["time"] for e in mine if e["kind"] == "lump_reported"]
        if not lumps:
            continue
        ranked, on = _signals(s)
        t = s["t"].to_numpy()
        contact_t = t[on]

        def window(k: str, at: float) -> float:
            m = on & (t >= at - before) & (t <= at + after)
            return float(np.nanmean(ranked[k][m])) if m.any() else np.nan

        for k in observed:
            observed[k] += [window(k, at) for at in lumps]
            random_draws[k].append(np.array([[window(k, at) for at in rng.choice(contact_t, len(lumps))]
                                             for _ in range(shuffles)]))
    signals = []
    for name, k in SIGNALS.items():
        obs = np.array(observed[k], float)
        if not len(obs):
            continue
        null = np.nanmean(np.concatenate(random_draws[k], axis=1), axis=1)       # mean over all lump reports, per shuffle
        mean_obs = float(np.nanmean(obs))
        signals.append({"signal": name, "at_lump_reports": mean_obs, "at_random_moments": float(null.mean()),
                        "p_value": float((np.sum(null >= mean_obs) + 1) / (len(null) + 1))})
    return {
        "sessions": sessions,
        "side_switches": len(switch_errors),
        "side_switch_median_error_s": float(np.median(switch_errors)) if switch_errors else None,
        "side_switch_within_10s": float(np.mean(np.array(switch_errors) <= 10)) if switch_errors else None,
        "lump_reports": int(len(observed["force"])),
        "window": f"{before:g} s before to {after:g} s after each report",
        "shuffles": shuffles,
        "signals": signals,
    }


if __name__ == "__main__":
    from .. import processing
    from ..data import io
    dataset = io.load_dataset(config.DATA_DIR, config.DEFAULT_VERSION)
    events = io.load_events(dataset.folder)
    procs = {e.exam_id: processing.process(e, dataset.geometry) for e in dataset.exams}
    r = transcript_check(procs, events)
    print(f"{r['sessions']} transcribed sessions.")
    print(f"Side switches: {r['side_switches']}, median timing difference {r['side_switch_median_error_s']:.1f} s, "
          f"{100 * r['side_switch_within_10s']:.0f}% within 10 s.")
    print(f"Lump reports: {r['lump_reports']} ({r['window']}), {r['shuffles']} random shuffles:")
    for sig in r["signals"]:
        print(f"  {sig['signal']:30s} {sig['at_lump_reports']:.2f} vs random {sig['at_random_moments']:.2f}  p = {sig['p_value']:.2f}")
