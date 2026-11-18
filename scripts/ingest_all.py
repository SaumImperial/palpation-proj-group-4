"""Ingest every raw file listed in data/metadata.csv into data/processed/.

Run from the repo root::

    python scripts/ingest_all.py            # skip sessions already cached
    python scripts/ingest_all.py --force    # re-ingest everything
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import config  # noqa: E402
from app.data import io as data_io  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    meta_path, raw_dir, processed_dir = config.metadata_csv(), config.raw_dir(), config.processed_dir()
    if not meta_path.is_file():
        sys.exit(f"{meta_path} not found; run scripts/make_metadata.py first")
    entries = data_io.list_sessions(meta_path, processed_dir)
    ok = skipped = failed = 0
    for e in entries:
        if e["ingested"] and not args.force:
            skipped += 1
            continue
        raw = raw_dir / e["raw_file"]
        t0 = time.time()
        try:
            s = data_io.ingest(raw, meta_path, processed_dir)
            print(f"{s.id}: {s.n_frames} frames, {s.duration_s:.0f}s, pad={'yes' if s.has_pressure_pad else 'no'} ({time.time() - t0:.1f}s)")
            ok += 1
        except Exception as exc:  # noqa: BLE001
            print(f"{e['session_id']}: FAILED: {exc}")
            failed += 1
    print(f"ingested {ok}, skipped {skipped}, failed {failed}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
