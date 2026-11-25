"""List candidate session videos with their durations, and add them to data/videos.csv.

Run from the repo root::

    python scripts/list_videos.py "../Data/Videos"      # or any folder
    python scripts/list_videos.py --copy ID014=IMG_9627.MOV ...   # copy into data/videos and list it in data/videos.csv

Durations use ffprobe when available, otherwise the file is listed without one.
The recordings and the videos were not synchronised (previous reports aligned
them by the first visible press), so set ``video_offset_s`` in data/videos.csv by eye:
positive when the video started before the sensors.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api import config  # noqa: E402

VIDEO_EXT = {".mov", ".mp4", ".m4v", ".webm"}


def duration_s(path: Path) -> float | None:
    if not shutil.which("ffprobe"):
        return None
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip())
    except (ValueError, subprocess.SubprocessError):
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?", type=Path)
    ap.add_argument("--copy", nargs="*", default=[], metavar="SESSION=FILE", help="copy FILE from the folder into data/videos and list it for SESSION in data/videos.csv")
    args = ap.parse_args()
    if args.folder:
        files = sorted(p for p in args.folder.rglob("*") if p.suffix.lower() in VIDEO_EXT)
        print(f"{len(files)} videos under {args.folder}")
        for p in files:
            d = duration_s(p)
            print(f"  {p.relative_to(args.folder)}  {p.stat().st_size / 1e6:7.1f} MB  {('%d:%02d' % divmod(int(d), 60)) if d else '--:--'}")
    if args.copy:
        table = config.DATA_DIR / config.VIDEOS_FILE
        rows = list(csv.DictReader(table.open())) if table.is_file() else []
        config.VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
        for item in args.copy:
            sid, name = item.split("=", 1)
            src = (args.folder / name) if args.folder else Path(name)
            dest = config.VIDEOS_DIR / Path(name).name
            if not dest.exists():
                shutil.copy2(src, dest)
            row = next((r for r in rows if r["subject"] == sid), None)
            if row is None:
                rows.append({"subject": sid, "video_file": dest.name, "video_offset_s": "0"})
            else:
                row["video_file"] = dest.name
            print(f"{sid} -> {dest}")
        with table.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["subject", "video_file", "video_offset_s"])
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in ("subject", "video_file", "video_offset_s")})

if __name__ == "__main__":
    main()
