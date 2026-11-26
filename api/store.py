"""Access to real sessions for the API: metadata listing plus a small in-memory
cache of loaded sessions so repeated plot requests do not re-read parquet."""

from __future__ import annotations

import csv
import json
import shutil
import threading
from datetime import date as _date
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException

from . import config
from .data import io as data_io
from .data.models import Session

_CACHE_SIZE = 4


@lru_cache(maxsize=_CACHE_SIZE)
def _load(session_id: str, processed_dir: str, stamp: float) -> Session:
    return data_io.load_session(session_id, processed_dir)


def _stamp(session_id: str) -> float:
    pq = config.processed_dir() / f"{session_id}.parquet"
    return pq.stat().st_mtime if pq.is_file() else -1.0


_derived_cache: dict[str, tuple[tuple, object]] = {}
_derived_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _data_stamp() -> tuple:
    paths = [config.metadata_csv(), config.model_mesh_json(), config.session_offsets_json(), config.lumps_csv()]
    return tuple(p.stat().st_mtime if p.is_file() else -1 for p in paths) + tuple(
        sorted(p.stat().st_mtime for p in config.processed_dir().glob("*.parquet")) if config.processed_dir().is_dir() else ()
    )


def cached(name: str, compute, persist: bool = False):
    """``compute()`` once per data state (processed cache, metadata, model, lumps), then from memory.

    Concurrent callers wait for the first computation instead of repeating
    it. With ``persist`` the JSON-serialisable result is also written to
    ``data/processed/derived_<name>.json`` with its stamp, so a server
    restart does not recompute it (useful for the slow ML analysis).
    """
    stamp = _data_stamp()
    hit = _derived_cache.get(name)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    with _locks_guard:
        lock = _derived_locks.setdefault(name, threading.Lock())
    with lock:
        hit = _derived_cache.get(name)
        if hit is not None and hit[0] == stamp:
            return hit[1]
        path = config.processed_dir() / f"derived_{name}.json"
        if persist and path.is_file():
            try:
                blob = json.loads(path.read_text())
                if tuple(tuple(x) if isinstance(x, list) else x for x in blob.get("stamp", [])) == _flat(stamp):
                    _derived_cache[name] = (stamp, blob["value"])
                    return blob["value"]
            except (OSError, ValueError, KeyError):
                pass
        value = compute()
        _derived_cache[name] = (stamp, value)
        if persist:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"stamp": list(_flat(stamp)), "value": value}))
            except (OSError, TypeError):
                pass
        return value


def _flat(stamp: tuple) -> tuple:
    return tuple(float(x) for x in stamp)


def features_table(compute_row) -> list[dict]:
    """Per-session feature rows for every ingested session, cached until the
    data change. ``compute_row(entry)`` builds one row (routes supply it so
    the pipeline stays in one place)."""
    return cached("features", lambda: [compute_row(e) for e in list_sessions() if e["ingested"]])


def model_offset(session_id: str) -> tuple[float, float, float] | None:
    """Per-session model shift from data/model/session_offsets.json, if fitted."""
    path = config.session_offsets_json()
    if not path.is_file():
        return None
    try:
        entry = json.loads(path.read_text()).get(session_id)
    except (OSError, ValueError):
        return None
    return tuple(entry["model_offset_mm"]) if entry else None


def list_sessions() -> list[dict]:
    try:
        return data_io.list_sessions(config.metadata_csv(), config.processed_dir())
    except FileNotFoundError:
        raise HTTPException(
            status_code=503,
            detail=f"{config.metadata_csv()} not found; run scripts/make_metadata.py then scripts/ingest_all.py",
        )


def session_entry(session_id: str) -> dict:
    for entry in list_sessions():
        if entry["session_id"] == session_id:
            return entry
    raise HTTPException(status_code=404, detail=f"unknown session {session_id!r}")


def load_session(session_id: str) -> Session:
    entry = session_entry(session_id)
    if not entry["ingested"]:
        raise HTTPException(status_code=409, detail=f"session {session_id!r} not ingested yet; run scripts/ingest_all.py")
    return _load(session_id, str(config.processed_dir()), _stamp(session_id))


def add_upload(tmp_path: Path, filename: str, participant_id: str, role: str, experience_level: str, when: _date, notes: str | None) -> Session:
    """Store an uploaded raw file, append its metadata row and ingest it."""
    raw_dir = config.raw_dir()
    raw_dir.mkdir(parents=True, exist_ok=True)
    dest = raw_dir / Path(filename).name
    if dest.exists():
        raise HTTPException(status_code=409, detail=f"{dest.name} already exists in data/raw")
    session_id = data_io.session_id_from_filename(dest)
    meta_path = config.metadata_csv()
    if meta_path.is_file():
        existing = data_io.load_metadata(meta_path)
        if session_id in existing.index:
            raise HTTPException(status_code=409, detail=f"session {session_id} already in metadata.csv")
    shutil.move(str(tmp_path), dest)
    is_new = not meta_path.is_file()
    with meta_path.open("a", newline="") as fh:
        w = csv.writer(fh)
        if is_new:
            w.writerow(data_io.METADATA_COLUMNS)
        w.writerow([session_id, participant_id, role, experience_level, when.isoformat(), dest.name, notes or ""])
    try:
        return data_io.ingest(dest, meta_path, config.processed_dir())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"{dest.name} rejected: {exc}")


def set_video(session_id: str, video_file: str | None, offset_s: float) -> None:
    """Write ``video_file`` / ``video_offset_s`` for one row of metadata.csv (other columns untouched)."""
    meta_path = config.metadata_csv()
    if not meta_path.is_file():
        raise HTTPException(status_code=503, detail=f"{meta_path} not found")
    if video_file:
        name = Path(video_file).name
        if name != video_file or not (config.videos_dir() / name).is_file():
            raise HTTPException(status_code=404, detail=f"video {video_file!r} not found under data/videos")
    with meta_path.open(newline="") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    for col in ("video_file", "video_offset_s"):
        if col not in fields:
            fields.append(col)
    hit = False
    for r in rows:
        if r["session_id"].strip().upper() == session_id:
            r["video_file"] = video_file or ""
            r["video_offset_s"] = f"{float(offset_s):.2f}" if video_file else ""
            hit = True
    if not hit:
        raise HTTPException(status_code=404, detail=f"unknown session {session_id!r}")
    tmp = meta_path.with_suffix(".csv.tmp")
    with tmp.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    tmp.replace(meta_path)


_VIDEO_SUFFIXES = {".mp4", ".m4v", ".mov", ".webm"}


def list_videos() -> list[dict]:
    """Clips under data/videos with size, duration and creation time (from the movie header when readable)."""
    vdir = config.videos_dir()
    if not vdir.is_dir():
        return []
    mapped: dict[str, list[str]] = {}
    try:
        for e in list_sessions():
            if e.get("video_file"):
                mapped.setdefault(Path(e["video_file"]).name, []).append(e["session_id"])
    except HTTPException:
        pass
    out = []
    for p in sorted(vdir.iterdir()):
        if p.suffix.lower() not in _VIDEO_SUFFIXES or p.name.startswith("."):
            continue
        created, duration = _movie_header(p)
        out.append({"file": p.name, "size_mb": round(p.stat().st_size / 1e6, 1), "duration_s": duration, "created": created, "sessions": mapped.get(p.name, [])})
    out.sort(key=lambda v: (v["created"] or "9999", v["file"]))
    return out


def _movie_header(path: Path) -> tuple[str | None, float | None]:
    """Creation time (ISO, UTC) and duration from the QuickTime/MP4 ``mvhd`` atom, without ffprobe."""
    import datetime as _dt
    import struct

    def atoms(f, start, end):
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

    try:
        with path.open("rb") as f:
            end = path.stat().st_size
            for typ, a, b in atoms(f, 0, end):
                if typ != b"moov":
                    continue
                for t2, a2, _b2 in atoms(f, a, b):
                    if t2 == b"mvhd":
                        f.seek(a2)
                        version = f.read(1)[0]
                        f.seek(a2 + 4)
                        if version == 1:
                            ct, _mt, ts, du = struct.unpack(">QQIQ", f.read(28))
                        else:
                            ct, _mt, ts, du = struct.unpack(">IIII", f.read(16))
                        created = (_dt.datetime(1904, 1, 1) + _dt.timedelta(seconds=ct)).isoformat() if ct else None
                        return created, round(du / ts, 1) if ts else None
    except (OSError, struct.error):
        pass
    return None, None
