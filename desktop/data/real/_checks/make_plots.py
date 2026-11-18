"""Stage 1 quick-look plots for three raw recordings. Reads only; writes PNGs next to itself.

    .venv/bin/python data/real/_checks/make_plots.py
"""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from compare_versions import HFF, RAW, load  # noqa: E402

NAVEL = (174.5, 56.4, -16.4)
PICKS = {"ID007": "short", "ID009": "typical", "ID005": "long"}
PRESS = 0.3


def plot(subject, label):
    d = load(RAW, subject)[0]
    t = d.t.to_numpy()
    rest = {h: float(np.median(d[f"{h}f"][:100])) for h in "LR"}
    fig, ax = plt.subplots(3, 2, figsize=(13, 10), gridspec_kw={"width_ratios": [2, 1]})
    fig.suptitle(f"{subject} raw data ({label}: {t[-1]:.0f} s, {len(d)} rows)", fontsize=13)

    for k, (h, name) in enumerate((("L", "Left index finger"), ("R", "Right index finger"))):
        a = ax[k, 0]
        for axis, colour in zip("xyz", ("tab:blue", "tab:green", "tab:red")):
            a.plot(t, d[f"{h}{axis}"], colour, lw=0.8, label=axis.upper())
        a.axhline(300, color="grey", ls=":", lw=0.8); a.axhline(-300, color="grey", ls=":", lw=0.8)
        a.set_ylabel("position (mm)"); a.set_title(f"{name}: X, Y, Z against time", fontsize=10)
        a.legend(loc="upper right", ncol=3, fontsize=8)

    a = ax[2, 0]
    for h, colour in (("L", "tab:blue"), ("R", "tab:orange")):
        f = d[f"{h}f"].to_numpy() - rest[h]
        a.plot(t, np.clip(f, -1, 5), colour, lw=0.8, label=f"{h} (resting offset {rest[h]:+.2f} N removed)")
        spikes = f > 5
        a.plot(t[spikes], np.full(spikes.sum(), 5.0), "v", color=colour, ms=4)
    a.axhline(PRESS, color="grey", ls=":", lw=0.8)
    a.set_ylim(-1, 5.3); a.set_xlabel("time (s)"); a.set_ylabel("force (N)")
    a.set_title("Force against time (clipped at 5 N; triangles mark spikes above 5 N)", fontsize=10)
    a.legend(loc="upper right", fontsize=8)

    # top-down view: Z across, X down, left finger while pressing
    a = ax[0, 1]
    gs = a.get_gridspec()
    for r in range(3):
        ax[r, 1].remove()
    a = fig.add_subplot(gs[:, 1])
    f = d.Lf.to_numpy() - rest["L"]
    ok = (d[["Lx", "Lz"]].abs() <= 300).all(axis=1).to_numpy()
    on = (f > PRESS) & (f < 5) & ok
    a.plot(d.Lz[ok], d.Lx[ok], color="0.85", lw=0.5, zorder=1)
    sc = a.scatter(d.Lz[on], d.Lx[on], c=f[on], cmap="viridis", s=7, vmin=0.3, vmax=3, zorder=2)
    a.plot(NAVEL[2], NAVEL[0], "r*", ms=12, zorder=3); a.annotate("navel", (NAVEL[2], NAVEL[0]), textcoords="offset points", xytext=(6, 6))
    a.set_xlim(-260, 260); a.set_ylim(300, -200); a.set_aspect("equal")
    a.set_xlabel("Z across the chest (mm)"); a.set_ylabel("X (mm), head at the top")
    a.set_title(f"Top-down: left finger while pressing\n({on.sum()} samples above {PRESS} N; grey = whole path)", fontsize=10)
    fig.colorbar(sc, ax=a, label="force (N)", shrink=0.6)
    fig.tight_layout()
    out = HERE / f"{subject}_{label}.png"
    fig.savefig(out, dpi=110)
    plt.close(fig)
    print("saved", out.name)


def pad_plot():
    hff, pad = load(HFF, "ID014", True)
    base = np.median(pad[:60], axis=0).reshape(44, 52)
    rise = (pad.reshape(-1, 44, 52) - base).clip(min=0)
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.6))
    for a, img, title in ((ax[0], base, "Resting frame (first 5 s)"), (ax[1], rise.sum(0), "Rise summed over the exam"),
                          (ax[2], rise.max(0), "Highest rise per cell")):
        im = a.imshow(img, cmap="magma", aspect="equal")
        a.set_title(title); a.set_xlabel("column 0..51 (follows Z)"); a.set_ylabel("row 0..43 (follows X)")
        fig.colorbar(im, ax=a, shrink=0.8)
    fig.suptitle("ID014: the 2,288 extra columns reshaped to 44 rows x 52 columns")
    fig.tight_layout()
    fig.savefig(HERE / "ID014_pad_columns.png", dpi=110)
    plt.close(fig)
    print("saved ID014_pad_columns.png")


if __name__ == "__main__":
    for subject, label in PICKS.items():
        plot(subject, label)
    pad_plot()
