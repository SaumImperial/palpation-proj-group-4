"""Stage 1: what differs between raw, high-force-filtered and moving-average files. Reads only.

    .venv/bin/python data/real/_checks/compare_versions.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

BACKUP = Path(__file__).parent.parent / "Backup"
RAW, HFF, MAF = BACKUP / "raw data", BACKUP / "high force filtered", BACKUP / "Moving average filter"
COLS = ["t", "Lx", "Ly", "Lz", "Lq1", "Lq2", "Lq3", "Lq4", "Lf", "Rx", "Ry", "Rz", "Rq1", "Rq2", "Rq3", "Rq4", "Rf"]


def load(folder, subject, pad=False):
    path = next(folder.glob(f"{subject}*.csv"))
    df = pd.read_csv(path, header=None, usecols=None if pad else range(17))
    core = df.iloc[:, :17].copy()
    core.columns = COLS
    frames = df.iloc[:, 17:17 + 2288].to_numpy(float) if pad and df.shape[1] >= 2305 else None
    return core, frames


def nearest_rows(t_from, t_to):
    """For each time in t_from, index of the closest time in t_to and the distance."""
    i = np.clip(np.searchsorted(t_to, t_from), 1, len(t_to) - 1)
    i = np.where(np.abs(t_from - t_to[i - 1]) <= np.abs(t_to[i] - t_from), i - 1, i)
    return i, np.abs(t_to[i] - t_from)


def compare(subject, pad):
    print(f"\n================ {subject} ================")
    raw, raw_pad = load(RAW, subject, pad)
    hff, hff_pad = load(HFF, subject, pad)
    maf, maf_pad = load(MAF, subject, True)
    print("rows raw/hff/maf:", len(raw), len(hff), len(maf))
    print("time raw %.3f..%.3f  hff %.3f..%.3f  maf %.3f..%.3f" % (
        raw.t.iloc[0], raw.t.iloc[-1], hff.t.iloc[0], hff.t.iloc[-1], maf.t.iloc[0], maf.t.iloc[-1]))

    # ---- raw -> hff -------------------------------------------------------
    i, gap = nearest_rows(hff.t.to_numpy(), raw.t.to_numpy())
    print("hff rows matched to a raw row within 1 ms: %d of %d (worst gap %.4f s)" % ((gap < 1e-3).sum(), len(hff), gap.max()))
    m = raw.iloc[i].reset_index(drop=True)
    for c in ("Lx", "Ly", "Lz", "Rx", "Ry", "Rz", "Lq1", "Rq4"):
        d = hff[c].to_numpy() - m[c].to_numpy()
        print(f"  hff-raw {c}: median {np.median(d):+.4f}  max |d| {np.abs(d).max():.4f}")
    for c in ("Lf", "Rf"):
        d = hff[c].to_numpy() - m[c].to_numpy()
        print(f"  hff-raw {c}: median {np.median(d):+.4f}  sd {d.std():.4f}  min {d.min():+.4f}  max {d.max():+.4f}")
        early = raw.loc[raw.t < hff.t.iloc[0], c]
        print(f"     raw {c} before hff starts: mean {early.mean():+.4f}  median {early.median():+.4f}  (rows {len(early)})")

    kept = np.zeros(len(raw), bool)
    kept[i[gap < 0.05]] = True
    dropped = raw.loc[~kept]
    before = dropped.t < hff.t.iloc[0]
    after = dropped.t > hff.t.iloc[-1]
    middle = dropped.loc[~before & ~after]
    print("raw rows dropped: %d  (before start %d, after end %d, in the middle %d)" % (len(dropped), before.sum(), after.sum(), len(middle)))
    if len(middle):
        big = (middle.Lf > 5) | (middle.Rf > 5)
        off_l = np.median(hff.Lf.to_numpy() - m.Lf.to_numpy())
        off_r = np.median(hff.Rf.to_numpy() - m.Rf.to_numpy())
        corrected = np.maximum(middle.Lf + off_l, middle.Rf + off_r)
        print("  middle rows with raw force > 5 N: %d;  corrected force of the rest: min %.2f  median %.2f  max %.2f" % (
            big.sum(), corrected[~big].min() if (~big).any() else np.nan,
            corrected[~big].median() if (~big).any() else np.nan, corrected[~big].max() if (~big).any() else np.nan))
        far = (middle[["Lx", "Ly", "Lz", "Rx", "Ry", "Rz"]].abs() > 300).any(axis=1)
        print("  middle rows with a position beyond 300 mm: %d" % far.sum())
    keep_raw = raw.loc[kept]
    print("  highest corrected force kept: L %.3f  R %.3f ;  raw rows > 5 N kept: %d" % (
        hff.Lf.max(), hff.Rf.max(), ((keep_raw.Lf > 5) | (keep_raw.Rf > 5)).sum()))
    if raw_pad is not None and hff_pad is not None:
        d = hff_pad - raw_pad[i]
        print("  pad hff-raw: max |d| %.2e" % np.nanmax(np.abs(d)))

    # ---- hff -> maf -------------------------------------------------------
    h = hff[COLS].to_numpy()
    n = len(maf)
    print("maf rows = hff rows - %d" % (len(hff) - n))
    options = {"same row": h[:n], "mean of rows i,i+1": (h[:n] + h[1:n + 1]) / 2,
               "mean of rows i..i+2": (h[:n - 1] + h[1:n] + h[2:n + 1]) / 3 if len(hff) >= n + 2 else None,
               "mean of rows i-1..i+1": None}
    if len(hff) == n + 1:
        options["mean of rows i,i+1"] = (h[:-1] + h[1:]) / 2
    mv = maf[COLS].to_numpy()
    for name, guess in options.items():
        if guess is None or len(guess) != len(mv):
            continue
        err = np.abs(mv - guess)
        print(f"  maf vs hff '{name}': worst error per column:",
              " ".join(f"{c}={err[:, k].max():.3g}" for k, c in enumerate(COLS) if c in ("t", "Lx", "Ly", "Lz", "Lq1", "Lf", "Rx", "Rf")))
    if maf_pad is not None and hff_pad is not None:
        print("  pad maf vs hff same row: max |d| %.2e ; vs mean of i,i+1: %.2e" % (
            np.abs(maf_pad - hff_pad[:n]).max(), np.abs(maf_pad - (hff_pad[:n] + hff_pad[1:n + 1]) / 2).max()))
    return raw, hff, maf


if __name__ == "__main__":
    compare("ID014", pad=True)
    compare("ID002", pad=False)
    compare("ID008", pad=False)
