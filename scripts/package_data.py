"""Build a private, portable data ZIP for Palpation Review. Run from the repository root."""

import argparse
import csv
import io
import math
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api import config
from api.data.io import subject_id, video_path


def package_data(root: Path, output: Path, include_events: bool = False) -> tuple[int, int]:
    """Export only recognised recordings, mapped clips and viewing assets. Never overwrite a ZIP."""
    root = root.resolve()
    files = {}
    subjects = set()
    for version, (name, _) in config.VERSIONS.items():
        ids = set()
        for path in sorted((root / name).glob("*.csv")):
            sid = subject_id(path.name)
            if not sid:
                continue
            if sid in ids:
                raise ValueError(f"Duplicate recording for {sid} in {name}")
            ids.add(sid)
            files[f"{name}/{path.name}"] = path
        if version == config.DEFAULT_VERSION and not ids:
            raise ValueError(f"Select the data folder containing {name} and videos.csv")
        subjects.update(ids)

    # Keep the playback columns only. Source filenames and matching notes stay with the team.
    manifest = io.StringIO()
    writer = csv.writer(manifest)
    writer.writerow(["subject", "video_file", "video_offset_s", "reliability"])
    matched = set()
    with (root / config.VIDEOS_FILE).open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            sid = (row.get("subject") or "").strip()
            if sid not in subjects or sid in matched:
                raise ValueError(f"Unknown or duplicate subject in videos.csv: {sid!r}")
            clip = video_path(root / "videos", (row.get("video_file") or "").strip())
            if not clip:
                raise ValueError(f"{sid}: missing, empty or invalid video in videos/")
            try:
                offset = float(row.get("video_offset_s") or "")
                if not math.isfinite(offset):
                    raise ValueError
            except ValueError:
                raise ValueError(f"{sid}: missing or invalid video_offset_s") from None
            name = sid + clip.suffix.lower()
            files[f"videos/{name}"] = clip
            rating = row.get("reliability")
            writer.writerow([sid, name, offset, rating if rating in ("High", "Manual") else ""])
            matched.add(sid)
    if not matched:
        raise ValueError("No video matches in videos.csv")

    for name in (config.GEOMETRY_FILE, f"model/{config.MESH_FILE}", f"model/{config.SURFACE_FILE}"):
        if (root / name).is_file():
            files[name] = root / name
    if include_events:
        files[config.EVENTS_FILE] = root / config.EVENTS_FILE
    for name, path in files.items():
        if not path.resolve().is_relative_to(root) or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing, empty or external file: {name}")

    with output.open("xb") as stream:
        with ZipFile(stream, "w", ZIP_DEFLATED, compresslevel=2) as archive:
            archive.writestr(config.VIDEOS_FILE, manifest.getvalue())
            for name, path in files.items():
                archive.write(path, name, ZIP_STORED if name.startswith("videos/") else ZIP_DEFLATED)
    return len(matched), len(subjects)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder containing raw data/, videos/ and videos.csv")
    parser.add_argument("output", type=Path, help="New private ZIP outside the repository")
    parser.add_argument("--include-events", action="store_true", help="Include a reviewed events.csv")
    args = parser.parse_args()
    try:
        count, total = package_data(args.folder, args.output, args.include_events)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    print(f"{count} of {total} examinations have video. Keep {args.output} private.")
