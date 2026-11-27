"""Build data/videos/ from the lab's session videos and the two matching spreadsheets.

    python scripts/prepare_videos.py \
        --matching ../data_video_matching-EN.xlsx \
        --rename ../rename_log.xlsx \
        --source ../Photos-1-001

For every examination the matching sheet links to a video with "High" reliability, this writes
one video per examination, data/videos/<ID>.mp4, and data/videos.csv with the time offset.
The files are repackaged, not re-encoded (the originals are already H.264 + AAC), with
"fast start" so the browser can jump to any point without downloading the whole file.

- matching sheet: subject -> video name (as renamed) and the lag between data and video
- rename log:     video name (as renamed) -> original file name in the source folder
- offset:         the video starts `lag` seconds after the recording, so
                  video time = recording time - lag, i.e. video_offset_s = -lag

Each session also has a second clip that starts after the sensor recording ended. Those are left
out by default; --append-extra joins them on after the matched video.
Needs ffmpeg on the PATH and openpyxl (pip install openpyxl). The originals are never changed.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api import config  # noqa: E402

COLUMNS = {"subject": "Subject ID", "video": "Matching video", "lag": "Motion-correlated lag(s)",
           "extra": "Additional video of the same session (outside data range)", "reliability": "Reliability"}


def read_sheet(path: Path) -> list[dict]:
    import openpyxl
    rows = list(openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True))
    head = [str(h).strip() if h is not None else "" for h in rows[0]]
    return [dict(zip(head, r)) for r in rows[1:] if any(v is not None for v in r)]


def matches(matching: Path, rename: Path, source: Path, minimum: str = "High") -> list[dict]:
    originals = {str(r["new"]).strip(): str(r["original"]).strip() for r in read_sheet(rename) if r.get("new")}
    found = []
    for row in read_sheet(matching):
        video = str(row.get(COLUMNS["video"]) or "").strip()
        reliability = str(row.get(COLUMNS["reliability"]) or "").strip()
        if not video or video.startswith("(") or reliability != minimum:
            continue
        extra = str(row.get(COLUMNS["extra"]) or "").strip()
        files = [source / originals[video]]
        extras = [source / originals[extra]] if extra in originals else []
        missing = [f for f in files + extras if not f.is_file()]
        if missing:
            print(f"  ! {row[COLUMNS['subject']]}: missing {', '.join(m.name for m in missing)}")
            continue
        found.append({"subject": str(row[COLUMNS["subject"]]).strip(), "files": files, "extras": extras,
                      "lag": float(row[COLUMNS["lag"]]), "reliability": reliability, "matched_as": video})
    return found


def remux(parts: list[Path], out: Path) -> None:
    """Join the parts (same camera, same settings) into one fast-start mp4 without re-encoding."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as listing:
        for p in parts:
            listing.write(f"file '{p.resolve().as_posix()}'\n")
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listing.name,
                        "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
    finally:
        Path(listing.name).unlink()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--matching", type=Path, required=True, help="data_video_matching-EN.xlsx")
    ap.add_argument("--rename", type=Path, required=True, help="rename_log.xlsx")
    ap.add_argument("--source", type=Path, required=True, help="folder with the original video files")
    ap.add_argument("--out", type=Path, default=config.VIDEOS_DIR, help="where to write <ID>.mp4 (default data/videos)")
    ap.add_argument("--append-extra", action="store_true", help="also join the second clip of each session")
    args = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not installed (macOS: brew install ffmpeg).")

    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for m in matches(args.matching, args.rename, args.source):
        parts = m["files"] + (m["extras"] if args.append_extra else [])
        out = args.out / f"{m['subject']}.mp4"
        print(f"{m['subject']}: {' + '.join(p.name for p in parts)} -> {out.name} (video starts {m['lag']:.1f} s after the data)")
        remux(parts, out)
        rows.append({"subject": m["subject"], "video_file": out.name, "video_offset_s": f"{-m['lag']:.1f}",
                     "source_files": ";".join(p.name for p in parts), "matched_as": m["matched_as"],
                     "reliability": m["reliability"]})

    table = config.DATA_DIR / config.VIDEOS_FILE
    with table.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["subject", "video_file", "video_offset_s"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n{len(rows)} video(s) written to {args.out}, listed in {table}")


if __name__ == "__main__":
    main()
