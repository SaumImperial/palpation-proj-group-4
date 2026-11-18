"""Write a metadata.csv template from the raw files in data/raw/.

Run from the repo root::

    python scripts/make_metadata.py            # writes data/metadata.csv if absent
    python scripts/make_metadata.py --force    # overwrite

Role and experience level are filled with ``unknown`` because the lab has not
yet told us who recorded what: edit the file by hand once they do. Dates come
from the filename when present. The output is gitignored (participant data).
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.data.io import METADATA_COLUMNS, date_from_filename, session_id_from_filename  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "metadata.csv")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if args.out.exists() and not args.force:
        sys.exit(f"{args.out} exists; use --force to overwrite")
    files = sorted(p for p in args.raw_dir.glob("*.csv"))
    if not files:
        sys.exit(f"no CSV files in {args.raw_dir}")

    with args.out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(METADATA_COLUMNS)
        for p in files:
            sid = session_id_from_filename(p)
            d = date_from_filename(p)
            w.writerow([sid, f"P{sid[2:]}", "unknown", "unknown", d.isoformat() if d else "", p.name, ""])
    print(f"wrote {len(files)} rows to {args.out}; fill in role, experience_level and missing dates")


if __name__ == "__main__":
    main()
