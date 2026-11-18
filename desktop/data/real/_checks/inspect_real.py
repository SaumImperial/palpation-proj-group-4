"""Stage 1 look at the real study files. Reads only; writes summary.json next to itself.

Run from the project root:
    .venv/bin/python data/real/_checks/inspect_real.py
"""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
BACKUP = HERE.parent / "Backup"
VERSIONS = {"raw": "raw data", "hff": "high force filtered", "maf": "Moving average filter"}
NAMES = (["t"] + [f"L_{c}" for c in ("x", "y", "z", "q1", "q2", "q3", "q4", "f")]
         + [f"R_{c}" for c in ("x", "y", "z", "q1", "q2", "q3", "q4", "f")])


def is_number(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def structure(path):
    """Things you can only learn from the raw text."""
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    first = lines[0].split(",")
    counts = np.array([line.count(",") + 1 for line in lines])
    filled = np.array([sum(1 for v in line.split(",") if v.strip()) for line in lines[:: max(len(lines) // 200, 1)]])
    return {
        "bytes": len(raw),
        "line_ending": "CRLF" if b"\r\n" in raw[:100000] else "LF",
        "lines": len(lines),
        "header": not is_number(first[0]),
        "delimiter": ",",
        "semicolons_or_tabs": (";" in lines[0]) or ("\t" in lines[0]),
        "fields_min": int(counts.min()), "fields_max": int(counts.max()),
        "filled_fields_min": int(filled.min()), "filled_fields_max": int(filled.max()),
        "number_style": "scientific" if re.search(r"\d[eE][+-]\d", lines[0]) else "plain",
    }


def summarise(path):
    info = structure(path)
    df = pd.read_csv(path, header=None, dtype=str, keep_default_na=False)
    core_text = df.iloc[:, :17]
    core = core_text.apply(pd.to_numeric, errors="coerce")
    core.columns = NAMES
    info["non_numeric_cells"] = int((core.isna() & (core_text.values != "")).sum().sum())
    info["empty_cells_in_first_17"] = int((core_text.values == "").sum())
    info["rows"] = len(core)

    extra = df.iloc[:, 17:].apply(pd.to_numeric, errors="coerce")
    info["extra_columns"] = int(extra.shape[1])
    info["extra_columns_with_numbers"] = int(extra.notna().any().sum())
    if info["extra_columns_with_numbers"]:
        vals = extra.to_numpy(float)
        info["extra_min"], info["extra_max"] = float(np.nanmin(vals)), float(np.nanmax(vals))
        info["extra_mean"] = float(np.nanmean(vals))
        info["extra_rows_complete"] = int(extra.notna().all(axis=1).sum())

    t = core["t"].to_numpy()
    dt = np.diff(t)
    info.update({
        "t_first": float(t[0]), "t_last": float(t[-1]), "duration_s": float(t[-1] - t[0]),
        "dt_mean": float(dt.mean()), "dt_median": float(np.median(dt)), "dt_std": float(dt.std()),
        "dt_min": float(dt.min()), "dt_max": float(dt.max()),
        "dt_p01": float(np.percentile(dt, 1)), "dt_p99": float(np.percentile(dt, 99)),
        "rate_hz": float(1 / np.median(dt)),
        "duplicate_times": int((dt == 0).sum()), "backwards_times": int((dt < 0).sum()),
        "gaps_over_3x": int((dt > 3 * np.median(dt)).sum()),
        "gaps_over_1s": int((dt > 1.0).sum()),
    })
    info["columns"] = {n: {"min": float(core[n].min()), "max": float(core[n].max()),
                           "mean": float(core[n].mean())} for n in NAMES}

    pos = core[[f"{h}_{a}" for h in "LR" for a in "xyz"]].to_numpy()
    info["rows_pos_over_300"] = int((np.abs(pos) > 300).any(axis=1).sum())
    info["rows_pos_over_660"] = int((np.abs(pos) > 660).any(axis=1).sum())
    for h in "LR":
        q = core[[f"{h}_q{i}" for i in (1, 2, 3, 4)]].to_numpy()
        norm = np.linalg.norm(q, axis=1)
        info[f"{h}_quat_norm_min"], info[f"{h}_quat_norm_max"] = float(norm.min()), float(norm.max())
        f = core[f"{h}_f"].to_numpy()
        p = np.percentile(f, [1, 5, 25, 50, 75, 90, 95, 99, 99.9])
        info[f"{h}_force"] = {
            "p01": p[0], "p05": p[1], "p25": p[2], "p50": p[3], "p75": p[4], "p90": p[5], "p95": p[6],
            "p99": p[7], "p999": p[8], "min": float(f.min()), "max": float(f.max()),
            "rows_over_5N": int((f > 5).sum()), "rows_under_minus_1N": int((f < -1).sum()),
            "share_over_0p1": float((f > 0.1).mean()), "share_over_0p5": float((f > 0.5).mean()),
            "share_over_1": float((f > 1).mean()), "share_over_2": float((f > 2).mean()),
        }
    return info, core


def main():
    out = {}
    for key, folder in VERSIONS.items():
        for path in sorted((BACKUP / folder).glob("*.csv")):
            info, _ = summarise(path)
            m = re.match(r"(ID\d+|test\d+)", path.name)
            info["subject"], info["version"], info["file"] = (m.group(1) if m else "?"), key, path.name
            out[f"{key}/{path.name}"] = info
            print(f"{key:4s} {info['subject']:7s} rows {info['rows']:7d}  {info['duration_s']:7.1f} s  "
                  f"{info['rate_hz']:6.1f} Hz  fields {info['fields_min']}-{info['fields_max']}  "
                  f"extra-num {info['extra_columns_with_numbers']:4d}  "
                  f"Lf max {info['L_force']['max']:7.2f}  Rf max {info['R_force']['max']:7.2f}", flush=True)
    (HERE / "summary.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
