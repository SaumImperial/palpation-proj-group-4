"""List candidate session videos with their durations to help fill metadata.csv.

Run from the repo root::

    python scripts/list_videos.py "../Data/Videos"      # or any folder
    python scripts/list_videos.py --copy ID014=IMG_9627.MOV ...   # copy into data/videos and set video_file

Durations use ffprobe when available, otherwise the file is listed without one.
The recordings and the videos were not synchronised (previous reports aligned
them by the first visible press), so set ``video_offset_s`` by eye in the app:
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
sys.path.insert(0, str(ROOT / "backend"))

from app import config  # noqa: E402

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
    ap.add_argument("--copy", nargs="*", default=[], metavar="SESSION=FILE", help="copy FILE from the folder into data/videos and map it to SESSION in metadata.csv")
    args = ap.parse_args()
    if args.folder:
        files = sorted(p for p in args.folder.rglob("*") if p.suffix.lower() in VIDEO_EXT)
        print(f"{len(files)} videos under {args.folder}")
        for p in files:
            d = duration_s(p)
            print(f"  {p.relative_to(args.folder)}  {p.stat().st_size / 1e6:7.1f} MB  {('%d:%02d' % divmod(int(d), 60)) if d else '--:--'}")
    if args.copy:
        meta_path = config.metadata_csv()
        rows = list(csv.DictReader(meta_path.open()))
        fields = list(rows[0].keys()) if rows else []
        for col in ("video_file", "video_offset_s"):
            if col not in fields:
                fields.append(col)
        config.videos_dir().mkdir(parents=True, exist_ok=True)
        for item in args.copy:
            sid, name = item.split("=", 1)
            src = (args.folder / name) if args.folder else Path(name)
            dest = config.videos_dir() / Path(name).name
            if not dest.exists():
                shutil.copy2(src, dest)
            for r in rows:
                if r["session_id"] == sid:
                    r["video_file"] = dest.name
                    r.setdefault("video_offset_s", "")
            print(f"{sid} -> data/videos/{dest.name}")
        with meta_path.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in fields})


if __name__ == "__main__":
    main()
