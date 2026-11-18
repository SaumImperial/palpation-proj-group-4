"""Generate the synthetic files in ``data/sample/``.

Run from the repo root::

    python scripts/make_sample_data.py

Everything produced here is random and tiny. It mimics the real raw format
(see backend/app/data/README.md) so the parser and tests have something to
chew on, but contains no measurement from a real participant.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sample"

N_ROWS, N_COLS = 44, 52
N_PAD = N_ROWS * N_COLS
SAMPLE_RATE_HZ = 12.0


def tracker_rows(rng: np.random.Generator, n_frames: int) -> list[list[float]]:
    t = np.arange(n_frames) / SAMPLE_RATE_HZ + rng.uniform(0, 0.001, n_frames)
    rows = []
    for k in range(n_frames):
        row = [t[k]]
        for _ in range(2):  # left index, right index
            pos = rng.uniform([150, 40, -80], [260, 240, 60])
            quat = rng.normal(size=4)
            quat /= np.linalg.norm(quat)
            force = max(0.0, rng.normal(1.0, 0.8))
            row += [*pos, *quat, force]
        rows.append([float(v) for v in row])
    return rows


def write_csv(path: Path, rows: list[list[float]], fmt: str = "%.5g") -> None:
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        for r in rows:
            w.writerow([fmt % v for v in r])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)

    # 1. tracker-only recording (like ID003): 17 columns, 24 frames
    write_csv(OUT / "sample_session_tracker_only.csv", tracker_rows(rng, 24))

    # 2. recording with the pressure pad (like ID014): 17 + 2288 columns, 12 frames
    rows = tracker_rows(rng, 12)
    for r in rows:
        pad = np.clip(rng.exponential(0.0005, N_PAD), 0, 0.01)
        r.extend(float(v) for v in pad)
    write_csv(OUT / "sample_session_with_pad.csv", rows, fmt="%.3g")

    # 3. sensor layout: grid units until the pad pitch is measured
    with (OUT / "layout_v1.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["sensor_id", "x", "y", "z"])
        for sid in range(N_PAD):
            row, col = divmod(sid, N_COLS)
            w.writerow([sid, col, row, 0])

    # 4. lumps and metadata
    with (OUT / "lumps.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["lump_id", "x", "y", "z", "radius"])
        w.writerows([["L1", 160.0, 80.0, 40.0, 8.0], ["L2", 210.0, 95.0, -10.0, 6.0], ["L3", 190.0, 70.0, 20.0, 10.0]])

    with (OUT / "metadata.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["session_id", "participant_id", "role", "experience_level", "date", "raw_file", "notes"])
        w.writerow(["SAMPLE-A", "P00", "student", "novice", "2021-09-08", "sample_session_tracker_only.csv", "synthetic"])
        w.writerow(["SAMPLE-B", "P00", "clinician", "expert", "2021-09-09", "sample_session_with_pad.csv", "synthetic"])

    print(f"wrote synthetic sample data to {OUT}")


if __name__ == "__main__":
    main()
