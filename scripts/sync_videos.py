"""Match the lab's hand videos to sessions and estimate the time offset.

The sensors and the phone videos were started by hand and never synchronised
(the previous reports aligned them by eye on the first visible press). This
script does it from the data:

1. For every video, a *motion energy* series: mean absolute difference between
   consecutive grey frames, sampled at ``RATE`` Hz (frames downscaled first).
   Video creation times (QuickTime ``mvhd``, UTC) narrow the candidates to the
   session's day when the raw file name carries a date.
2. For every session, an *activity* series at the same rate: fingertip speed
   of both fingers (module B cleaned positions) plus the finger force.
3. The two series are z-scored and cross-correlated over lags of
   ``+-MAX_LAG_S`` (the classic cross-correlation alignment, Knapp & Carter
   1976). With the lab's handheld close-up footage the correlations are weak
   (0.2-0.5), so the lag is only a first guess at ``video_offset_s`` (seconds
   to add to session time to get video time); refine it in the app.
4. Sessions whose raw file name carries a time are mapped to the clip that
   starts nearest to it (the first exam of the pair); undated sessions are left
   for assignment in the app (``--copy-all`` puts every clip in ``data/videos``).

Run from the repo root (venv active, ``opencv-python-headless`` installed)::

    python scripts/sync_videos.py "../Data/Videos"            # report only
    python scripts/sync_videos.py "../Data/Videos" --apply    # copy the matches into data/videos and fill metadata.csv

Motion series are cached in ``data/videos/.motion_cache.json`` so re-runs are
quick. Nothing here is committed: videos are participant data.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import shutil
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api import config  # noqa: E402
from api import processing as B  # noqa: E402
from api.data import io as data_io  # noqa: E402

RATE = 4.0  # Hz of both series
MAX_LAG_S = 60.0  # the phone and the sensors were started within a minute of each other
MIN_OVERLAP_FRAC = 0.6  # of the shorter series
SMOOTH_S = 1.0
MIN_CORR = 0.25  # below this the match is reported but not applied
VIDEO_EXT = {".mov", ".mp4", ".m4v"}
MIN_VIDEO_S = 20.0  # shorter clips are photos / live photos
LOCAL_UTC_OFFSET_H = 1.0  # the sessions' file names are British Summer Time; mvhd times are UTC
QT_EPOCH = dt.datetime(1904, 1, 1)


# ---------------------------------------------------------------------------
# video metadata without ffprobe
# ---------------------------------------------------------------------------


def _atoms(f, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        hdr = f.read(8)
        if len(hdr) < 8:
            return
        size, typ = struct.unpack(">I4s", hdr)
        hs = 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
            hs = 16
        elif size == 0:
            size = end - pos
        yield typ, pos + hs, pos + size
        pos += size


def video_created(path: Path) -> tuple[dt.datetime | None, float | None]:
    """Creation time (UTC) and duration in seconds from the QuickTime movie header."""
    with path.open("rb") as f:
        end = path.stat().st_size
        for typ, a, b in _atoms(f, 0, end):
            if typ != b"moov":
                continue
            for t2, a2, _b2 in _atoms(f, a, b):
                if t2 == b"mvhd":
                    f.seek(a2)
                    version = f.read(1)[0]
                    f.seek(a2 + 4)
                    if version == 1:
                        ct, _mt, ts, du = struct.unpack(">QQIQ", f.read(28))
                    else:
                        ct, _mt, ts, du = struct.unpack(">IIII", f.read(16))
                    return QT_EPOCH + dt.timedelta(seconds=ct), du / ts if ts else None
    return None, None


# ---------------------------------------------------------------------------
# series
# ---------------------------------------------------------------------------


def motion_energy(path: Path, rate: float = RATE, width: int = 160) -> np.ndarray:
    """Mean absolute frame difference at ``rate`` Hz, frames downscaled to ``width`` px."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, int(round(fps / rate)))
    out = []
    prev = None
    k = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if k % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            h = int(frame.shape[0] * width / frame.shape[1])
            g = cv2.cvtColor(cv2.resize(frame, (width, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
            if prev is not None:
                out.append(float(np.abs(g - prev).mean()))
            prev = g
        k += 1
    cap.release()
    return np.asarray(out)


def session_activity(session_id: str, rate: float = RATE) -> np.ndarray:
    """Fingertip speed (both fingers) plus force, resampled to ``rate`` Hz from session start."""
    s = data_io.load_session(session_id, config.processed_dir())
    t = s.timestamps - s.timestamps[0]
    act = np.zeros(len(t))
    for finger in range(2):
        pos, _ = B.clean_positions(s, finger)
        speed = np.linalg.norm(np.diff(pos, axis=0, prepend=pos[:1]), axis=1) / np.clip(np.diff(t, prepend=t[0] - 1 / 12), 1e-3, None)
        act += np.clip(speed, 0, 400) / 100.0 + B.finger_force(s, finger)
    grid = np.arange(0, t[-1], 1 / rate)
    return np.interp(grid, t, act)


def _z(x: np.ndarray, rate: float = RATE) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    n = max(1, int(SMOOTH_S * rate))
    if n > 1 and len(x) > n:
        x = np.convolve(x, np.ones(n) / n, mode="same")
    if len(x) < 2 or x.std() == 0:
        return np.zeros_like(x)
    return (x - x.mean()) / x.std()


def best_lag(video: np.ndarray, sensor: np.ndarray, rate: float = RATE, max_lag_s: float = MAX_LAG_S) -> tuple[float, float]:
    """Lag ``L`` (video time = session time + L) and normalised correlation at that lag.

    Requires an overlap of at least 60 s and ``MIN_OVERLAP_FRAC`` of the
    shorter series; correlation is computed over the overlapping part only.
    """
    v, s = _z(video, rate), _z(sensor, rate)
    best = (0.0, -1.0)
    min_overlap = max(int(60 * rate), int(MIN_OVERLAP_FRAC * min(len(v), len(s))))
    for lag in range(-int(max_lag_s * rate), int(max_lag_s * rate) + 1):
        # sensor index i aligns with video index i + lag
        if lag >= 0:
            n = min(len(s), len(v) - lag)
            if n < min_overlap:
                continue
            c = float((s[:n] * v[lag : lag + n]).mean())
        else:
            n = min(len(v), len(s) + lag)
            if n < min_overlap:
                continue
            c = float((s[-lag : -lag + n] * v[:n]).mean())
        if c > best[1]:
            best = (lag / rate, c)
    return best


# ---------------------------------------------------------------------------
# matching
# ---------------------------------------------------------------------------


def session_local_start(entry: dict) -> dt.datetime | None:
    """Local start time from a raw file name like 'ID003_ 08-09-2021 13-55.csv', else None."""
    import re

    m = re.search(r"(\d{2})-(\d{2})-(\d{4})\s+(\d{2})-(\d{2})", entry.get("raw_file", ""))
    if not m:
        return None
    d, mo, y, h, mi = (int(x) for x in m.groups())
    return dt.datetime(y, mo, d, h, mi)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path, help="folder with the lab videos (searched recursively)")
    ap.add_argument("--apply", action="store_true", help="copy the matched videos into data/videos and fill metadata.csv")
    ap.add_argument("--min-corr", type=float, default=MIN_CORR)
    ap.add_argument("--all-days", action="store_true", help="do not restrict dated sessions to videos near the file-name time")
    ap.add_argument("--matrix", action="store_true", help="print the best six candidates per session")
    ap.add_argument("--copy-all", action="store_true", help="also copy every clip of at least MIN_VIDEO_S into data/videos so the rest can be assigned in the app")
    args = ap.parse_args()

    videos = sorted(p for p in args.folder.rglob("*") if p.suffix.lower() in VIDEO_EXT and "(" not in p.name)
    cache_path = config.videos_dir() / ".motion_cache.json"
    cache = json.loads(cache_path.read_text()) if cache_path.is_file() else {}
    vinfo = {}
    for p in videos:
        created, dur = video_created(p)
        if dur is None or dur < MIN_VIDEO_S:
            continue
        key = f"{p.name}|{p.stat().st_size}"
        if key not in cache:
            print(f"  motion energy: {p.name} ({dur:.0f} s)", file=sys.stderr)
            cache[key] = motion_energy(p).tolist()
            config.videos_dir().mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache))
        vinfo[p.name] = {"path": p, "created_utc": created, "duration_s": dur, "motion": np.asarray(cache[key])}

    entries = [e for e in data_io.list_sessions(config.metadata_csv(), config.processed_dir()) if e["ingested"]]
    results = []
    for e in entries:
        sid = e["session_id"]
        act = session_activity(sid)
        start = session_local_start(e)
        cands = []
        for name, v in vinfo.items():
            if start is not None and not args.all_days and v["created_utc"] is not None:
                local = v["created_utc"] + dt.timedelta(hours=LOCAL_UTC_OFFSET_H)
                if abs((local - start).total_seconds()) > 10 * 60:
                    continue  # the first video of each pair starts within a minute or two of the file-name time
            if v["duration_s"] > e["duration_s"] + 15 or v["duration_s"] < 0.5 * e["duration_s"]:
                continue  # in every dated pair the sensors ran 8-25 s longer than the video
            lag, corr = best_lag(v["motion"], act)
            cands.append((corr, lag, name))
        cands.sort(reverse=True)
        results.append((sid, e["duration_s"], start, cands[:3]))

    print(f"\n{'session':8} {'dur':>5}  {'file-name time':16}  best match (corr, offset s, video start local, video s)   runner-up")
    chosen: dict[str, tuple[str, float, float]] = {}
    # Dated sessions: the video that starts nearest the file-name time is the first exam's
    # recording (the second clip of each pair starts a few minutes later). The correlation
    # lag is kept only as a first guess at the offset; the app lets the user refine it.
    for sid, dur, start, cands in results:
        if start is None:
            continue
        near = sorted(
            ((abs(((vinfo[n]["created_utc"] + dt.timedelta(hours=LOCAL_UTC_OFFSET_H)) - start).total_seconds()), n) for _c, _l, n in cands if vinfo[n]["created_utc"]),
        )
        if near and near[0][0] <= 10 * 60:
            name = near[0][1]
            lag = next((l for c, l, n in cands if n == name), 0.0)
            chosen[sid] = (name, lag, 1.0)
    for sid, dur, start, cands in results:
        if not cands:
            print(f"{sid:8} {dur:5.0f}  no candidate videos")
            continue
        corr, lag, name = cands[0]
        v = vinfo[name]
        local = (v["created_utc"] + dt.timedelta(hours=LOCAL_UTC_OFFSET_H)).strftime("%d %b %H:%M") if v["created_utc"] else "?"
        runner = f"{cands[1][2]} ({cands[1][0]:.2f})" if len(cands) > 1 else ""
        flag = "" if corr >= args.min_corr else "  (weak)"
        print(f"{sid:8} {dur:5.0f}  {start.strftime('%d %b %H:%M') if start else '-':16}  {name:14} corr {corr:.2f}  offset {lag:+6.1f}  {local}  {v['duration_s']:4.0f}s{flag}   {runner}")
        if args.matrix:
            for c2, l2, n2 in cands[:6]:
                v2 = vinfo[n2]
                loc2 = (v2["created_utc"] + dt.timedelta(hours=LOCAL_UTC_OFFSET_H)).strftime("%d %b %H:%M") if v2["created_utc"] else "?"
                print(f"{'':8} {'':5}  {'':16}    {n2:14} corr {c2:.2f}  offset {l2:+6.1f}  {loc2}  {v2['duration_s']:4.0f}s")
        if sid in chosen:
            print(f"{'':8} {'':5}  {'':16}  -> time match: {chosen[sid][0]} (offset guess {chosen[sid][1]:+.1f} s)")

    if not args.apply:
        print("\nre-run with --apply to copy the confident matches into data/videos and fill metadata.csv")
        return
    meta_path = config.metadata_csv()
    rows = list(csv.DictReader(meta_path.open()))
    fields = list(rows[0].keys())
    for col in ("video_file", "video_offset_s"):
        if col not in fields:
            fields.append(col)
    config.videos_dir().mkdir(parents=True, exist_ok=True)
    if args.copy_all:
        for name, v in vinfo.items():
            dest = config.videos_dir() / name
            if not dest.exists():
                shutil.copy2(v["path"], dest)
        print(f"copied {len(vinfo)} clips into {config.videos_dir()}")
    for sid, (name, lag, corr) in chosen.items():
        src = vinfo[name]["path"]
        dest = config.videos_dir() / name
        if not dest.exists():
            shutil.copy2(src, dest)
        for r in rows:
            if r["session_id"] == sid:
                r["video_file"] = name
                r["video_offset_s"] = f"{lag:.1f}"
        print(f"{sid} -> data/videos/{name} (offset guess {lag:+.1f} s)")
    with meta_path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    print(f"metadata written: {meta_path}")


if __name__ == "__main__":
    main()
