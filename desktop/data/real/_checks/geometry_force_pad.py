"""Stage 1: where the hands touch, how hard, and what the pad columns do. Reads only.

    .venv/bin/python data/real/_checks/geometry_force_pad.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from compare_versions import HFF, MAF, RAW, load  # noqa: E402

NAVEL = (174.5, 56.4, -16.4)
SUBJECTS = ["ID002", "ID003", "ID005", "ID006", "ID007", "ID008", "ID009", "ID010", "ID011",
            "ID013", "ID014", "ID015", "ID016", "ID018", "ID019"]
PRESS = 0.3      # N, only used here to pick "clearly touching" rows


def best(subject):
    """Full-precision filtered file: hff for ID013+, otherwise the moving-average file."""
    folder = HFF if subject >= "ID013" else MAF
    return load(folder, subject, pad=False)[0]


def rank_corr(a, b):
    return float(np.corrcoef(pd.Series(a).rank(), pd.Series(b).rank())[0, 1])


def pad_section():
    print("\n===== pad columns (ID014, high force filtered) =====")
    hff, pad = load(HFF, "ID014", True)
    base = np.median(pad[:60], axis=0)
    rise = (pad - base).clip(min=0).reshape(-1, 44, 52)
    total = rise.reshape(len(rise), -1).sum(1)
    both = (hff.Lf.clip(lower=0) + hff.Rf.clip(lower=0)).to_numpy()
    print("corr(pad total rise, L+R finger force): %.3f   rank corr %.3f" % (np.corrcoef(total, both)[0, 1], rank_corr(total, both)))
    lead_r = (hff.Rf > hff.Lf).to_numpy()
    fx, fz = np.where(lead_r, hff.Rx, hff.Lx), np.where(lead_r, hff.Rz, hff.Lz)
    on = (np.maximum(hff.Lf, hff.Rf) > 0.8).to_numpy() & (total > np.percentile(total, 60))
    s = np.maximum(rise.sum((1, 2)), 1e-12)
    row = (rise.sum(2) * np.arange(44)).sum(1) / s
    col = (rise.sum(1) * np.arange(52)).sum(1) / s
    for name, a in (("finger X", fx), ("finger Z", fz)):
        print("%s: corr with pad centre row %.3f, with pad centre column %.3f" % (
            name, np.corrcoef(a[on], row[on])[0, 1], np.corrcoef(a[on], col[on])[0, 1]))
    for name, a, b in (("X from row", row, fx), ("Z from col", col, fz), ("Z from row", row, fz), ("X from col", col, fx)):
        k = np.polyfit(a[on], b[on], 1)
        print("  %s: %.1f mm per cell, cell 0 at %.0f mm" % (name, k[0], k[1]))
    peak = rise.reshape(len(rise), -1).max(1)
    print("rise of the strongest cell: p50 %.5f  p90 %.5f  p99 %.5f ; resting noise sd per cell %.6f" % (
        *np.percentile(peak, [50, 90, 99]), pad[:60].std(axis=0).mean()))
    print("resting frame: median %.5f  max %.5f ; cells always 0: %d of 2288" % (np.median(base), base.max(), (pad.max(0) == 0).sum()))
    return base.reshape(44, 52), rise.sum(0)


def main():
    rows = []
    contact_pts = []
    for s in SUBJECTS:
        d = best(s)
        ok = (d[["Lx", "Ly", "Lz", "Rx", "Ry", "Rz"]].abs() <= 300).all(axis=1)
        d = d.loc[ok]
        dur = d.t.iloc[-1] - d.t.iloc[0]
        rec = {"subject": s, "rows": len(d)}
        for h in "LR":
            f = d[f"{h}f"].to_numpy()
            on = f > PRESS
            rec[f"{h}_rest"] = np.median(f[f < 0.1]) if (f < 0.1).any() else np.nan
            rec[f"{h}_rest_sd"] = f[f < 0.1].std() if (f < 0.1).any() else np.nan
            rec[f"{h}_touch_share"] = on.mean()
            rec[f"{h}_p50"] = np.median(f[on]) if on.any() else np.nan
            rec[f"{h}_p90"] = np.percentile(f[on], 90) if on.any() else np.nan
            rec[f"{h}_max"] = f.max()
            rec[f"{h}_z_touch"] = np.median(d[f"{h}z"][on]) if on.any() else np.nan
            if on.sum() > 20:
                contact_pts.append(pd.DataFrame({"s": s, "h": h, "x": d[f"{h}x"][on], "y": d[f"{h}y"][on],
                                                 "z": d[f"{h}z"][on], "f": f[on]}))
        rows.append(rec)
    table = pd.DataFrame(rows)
    print("===== force per subject (filtered files, N) =====")
    print(table.round(3).to_string(index=False))

    pts = pd.concat(contact_pts)
    print("\n===== where the fingers are while force > %.1f N (all subjects pooled, %d samples) =====" % (PRESS, len(pts)))
    for axis in "xyz":
        print("  %s: p01 %.0f  p05 %.0f  p25 %.0f  p50 %.0f  p75 %.0f  p95 %.0f  p99 %.0f" % (
            axis.upper(), *np.percentile(pts[axis], [1, 5, 25, 50, 75, 95, 99])))
    print("  by hand: L median z %.0f, R median z %.0f" % (pts[pts.h == "L"].z.median(), pts[pts.h == "R"].z.median()))
    hist, edges = np.histogram(pts.z, bins=np.arange(-260, 261, 20))
    print("  Z histogram (20 mm bins from -260):", hist.tolist())
    hist, edges = np.histogram(pts.x, bins=np.arange(-200, 361, 20))
    print("  X histogram (20 mm bins from -200):", hist.tolist())
    mid = NAVEL[2]
    for name, side in (("negative-Z side", pts[pts.z < mid]), ("positive-Z side", pts[pts.z >= mid])):
        print("  %s: %d samples (%d subjects)  x p05/p50/p95 %.0f/%.0f/%.0f   z %.0f/%.0f/%.0f   y %.0f/%.0f/%.0f" % (
            name, len(side), side.s.nunique(), *np.percentile(side.x, [5, 50, 95]),
            *np.percentile(side.z, [5, 50, 95]), *np.percentile(side.y, [5, 50, 95])))
        top = side[side.y >= np.percentile(side.y, 90)]
        print("     highest 10%% of touches (near the nipple?): x %.0f  z %.0f  y %.0f ;  relative to navel dx %.0f dz %.0f dy %.0f" % (
            top.x.median(), top.z.median(), top.y.median(), top.x.median() - NAVEL[0], top.z.median() - NAVEL[2], top.y.median() - NAVEL[1]))
    per = pts.groupby("s").agg(x50=("x", "median"), z05=("z", lambda v: np.percentile(v, 5)),
                               z95=("z", lambda v: np.percentile(v, 95)), y50=("y", "median"), n=("x", "size"))
    print(per.round(0).to_string())

    print("\n===== raw files: spikes over 5 N =====")
    tot = big = 0
    values = []
    for s in SUBJECTS:
        if s == "ID013":
            continue
        d = load(RAW, s)[0]
        f = d[["Lf", "Rf"]].to_numpy()
        tot += len(d); big += int((f > 5).any(axis=1).sum()); values.append(f[f > 5])
        on = (f - np.median(f[:100], axis=0) > PRESS).any(axis=1)
        print("  %s raw: first touch at %.1f s of %.1f s, rows > 5 N %d, resting offset L %+.2f R %+.2f N" % (
            s, d.t[on].iloc[0] if on.any() else np.nan, d.t.iloc[-1], (f > 5).any(axis=1).sum(), *np.median(f[:100], axis=0)))
    v = np.concatenate(values)
    print("  rows with either finger > 5 N: %d of %d (%.1f%%)" % (big, tot, 100 * big / tot))
    print("  those values: p10 %.0f  p50 %.0f  p90 %.0f  max %.0f ; share between 5 and 20 N: %.2f" % (
        *np.percentile(v, [10, 50, 90]), v.max(), ((v > 5) & (v < 20)).mean()))
    pad_section()


if __name__ == "__main__":
    main()
