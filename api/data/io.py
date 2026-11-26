"""Module A entry points: raw files in, validated :class:`Session` objects out.

Raw format (confirmed on the SiMMS recordings, see this package's README):
headerless CSV, one row per frame at ~12 Hz. Columns are
``time_s, L_pos(3), L_quat(4), L_force, R_pos(3), R_quat(4), R_force`` (17
tracker columns) followed, in later recordings, by 2288 pressure pad columns
(44 rows x 52 cols, row-major). Early recordings leave the pad columns empty
or omit them entirely.

Metadata (``data/metadata.csv``) is the single source of truth for labels:
``session_id, participant_id, role, experience_level, date, raw_file, notes``.
``scripts/make_metadata.py`` writes a template from the files in ``data/raw``.

The parquet cache (``data/processed/<session_id>.parquet`` + ``.json``) is
written by :func:`ingest` and read by :func:`load_session`.
"""

from __future__ import annotations

import json
import re
from datetime import date as _date
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .models import N_FINGERS, LayoutV1, Lump, Participant, Session

N_TRACKER_COLUMNS = 17
N_PAD_COLUMNS = LayoutV1.N_ROWS * LayoutV1.N_COLS  # 2288

METADATA_REQUIRED = ("session_id", "participant_id", "role", "experience_level", "date", "raw_file")
METADATA_OPTIONAL = ("notes", "video_file", "video_offset_s")
METADATA_COLUMNS = METADATA_REQUIRED + METADATA_OPTIONAL

# "ID099_ 01-02-2020 10-30.csv" -> id ID099, date 01-02-2020 (DD-MM-YYYY)
_FILENAME_RE = re.compile(r"^(?P<id>ID\d+)(?:[ _]+(?P<date>\d{2}-\d{2}-\d{4}))?.*\.csv$", re.IGNORECASE)

# validation limits
MAX_GAP_FRAMES = 5
MIN_DURATION_S = 0.5
MAX_PAD_VALUE = 1.0


def session_id_from_filename(path: str | Path) -> str:
    """``ID014.csv`` or ``ID099_ 01-02-2020 10-30.csv`` -> ``ID014`` / ``ID099``.

    Any other name falls back to its stem, upper-cased with spaces replaced by
    underscores (``my recording.csv`` -> ``MY_RECORDING``).
    """
    name = Path(path).name
    m = _FILENAME_RE.match(name)
    if m:
        return m.group("id").upper()
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(name).stem).strip("_").upper()
    if not stem:
        raise ValueError(f"cannot derive a session id from filename {name!r}")
    return stem


def date_from_filename(path: str | Path) -> _date | None:
    """The DD-MM-YYYY date embedded in some raw filenames, else None."""
    m = _FILENAME_RE.match(Path(path).name)
    if not m or not m.group("date"):
        return None
    return datetime.strptime(m.group("date"), "%d-%m-%Y").date()


def _read_raw_csv(path: Path) -> np.ndarray:
    """Read a headerless raw CSV to a float array, keeping empty cells as NaN."""
    df = pd.read_csv(path, header=None, dtype=np.float64, na_values=[""], engine="c")
    if df.shape[1] == N_TRACKER_COLUMNS + N_PAD_COLUMNS + 1 and df.iloc[:, -1].isna().all():
        df = df.iloc[:, :-1]  # trailing comma on every row
    return df.to_numpy()


def parse_session(
    path: str | Path,
    participant: Participant,
    session_id: str | None = None,
    date: _date | None = None,
) -> Session:
    """Read one raw CSV recording and return an unvalidated :class:`Session`.

    Parameters
    ----------
    path:
        Raw file under ``data/raw/``.
    participant:
        Who recorded it (looked up by :func:`load_metadata`).
    session_id:
        Overrides the id derived from the filename (e.g. ``ID014``).
    date:
        Overrides the date derived from the filename. When neither gives one
        the session's ``date`` is ``None``.

    Returns
    -------
    Session
        ``timestamps`` from column 0; ``finger_positions``, ``finger_orientations``
        and ``finger_forces`` from columns 1..16; ``readings`` from the 2288 pad
        columns, or ``None`` when they are absent or empty. ``sample_rate_hz`` is
        ``1 / median(diff(timestamps))``.

    Raises
    ------
    FileNotFoundError, ValueError
        Missing file, or a column count that is neither 17 nor 17 + 2288.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    sid = session_id or session_id_from_filename(path)
    when = date or date_from_filename(path)

    arr = _read_raw_csv(path)
    n_frames, n_cols = arr.shape
    if n_cols not in (N_TRACKER_COLUMNS, N_TRACKER_COLUMNS + N_PAD_COLUMNS):
        raise ValueError(
            f"{path.name}: expected {N_TRACKER_COLUMNS} or {N_TRACKER_COLUMNS + N_PAD_COLUMNS} columns, got {n_cols}"
        )
    if n_frames < 2:
        raise ValueError(f"{path.name}: needs at least 2 frames, got {n_frames}")

    timestamps = arr[:, 0]
    tracker = arr[:, 1:N_TRACKER_COLUMNS].reshape(n_frames, N_FINGERS, 8)  # pos(3) quat(4) force(1) per finger
    finger_positions = tracker[:, :, 0:3]
    finger_orientations = tracker[:, :, 3:7]
    finger_forces = tracker[:, :, 7]

    readings: np.ndarray | None = None
    if n_cols > N_TRACKER_COLUMNS:
        pad = arr[:, N_TRACKER_COLUMNS:]
        if not np.isnan(pad).all():
            readings = pad

    dt = np.diff(timestamps)
    sample_rate_hz = float(1.0 / np.median(dt)) if np.median(dt) > 0 else 0.0

    return Session(
        id=sid,
        participant=participant,
        date=when,
        sample_rate_hz=sample_rate_hz,
        readings=readings,
        timestamps=timestamps,
        finger_positions=finger_positions,
        finger_orientations=finger_orientations,
        finger_forces=finger_forces,
        layout=LayoutV1() if readings is not None else None,
        source_file=path.name,
    )


def load_lumps(path: str | Path) -> list[Lump]:
    """Load ``data/lumps.csv`` (``lump_id,x,y,z,radius`` in mm, tracker frame).

    Returns an empty list when the file does not exist yet.

    Raises
    ------
    ValueError
        Missing columns.
    """
    path = Path(path)
    if not path.is_file():
        return []
    df = pd.read_csv(path)
    expected = {"lump_id", "x", "y", "z", "radius"}
    if not expected.issubset(df.columns):
        raise ValueError(f"{path.name}: expected columns {sorted(expected)}, got {list(df.columns)}")
    return [Lump(str(r.lump_id), (float(r.x), float(r.y), float(r.z)), float(r.radius)) for r in df.itertuples(index=False)]


def load_metadata(path: str | Path) -> pd.DataFrame:
    """Load ``data/metadata.csv``, the single source of truth for labels.

    Returns
    -------
    pandas.DataFrame
        Indexed by ``session_id``, with ``date`` parsed to ``datetime.date``
        (missing dates stay ``None``) and a ``notes`` column (empty string when
        absent).

    Raises
    ------
    FileNotFoundError, ValueError
        Missing file, missing required columns or duplicate ``session_id``.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in METADATA_REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")
    for col in METADATA_OPTIONAL:
        if col not in df.columns:
            df[col] = ""
    df["session_id"] = df["session_id"].str.strip().str.upper()
    if df["session_id"].duplicated().any():
        dups = sorted(df.loc[df["session_id"].duplicated(), "session_id"].unique())
        raise ValueError(f"{path.name}: duplicate session_id {dups}")
    if (df["session_id"] == "").any():
        raise ValueError(f"{path.name}: empty session_id")

    def _parse(s: str) -> _date | None:
        s = s.strip()
        if not s:
            return None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"{path.name}: cannot parse date {s!r} (use YYYY-MM-DD)")

    df["date"] = df["date"].map(_parse)
    return df.set_index("session_id", drop=False)


def validate(session: Session, max_gap_frames: float = MAX_GAP_FRAMES) -> Session:
    """Check a parsed session and return it unchanged if it passes.

    Checks beyond what the :class:`Session` constructor already enforces:

    * timestamps strictly increasing, no gap larger than ``max_gap_frames``
      frames at the nominal rate (raise it for the lab's filtered exports,
      which drop whole rows around force glitches)
    * duration at least ``MIN_DURATION_S``
    * finger positions and orientations finite; quaternions near unit norm
    * forces finite. No magnitude check: the raw FingerTPS channel contains
      impulsive glitches (up to ~150 N, one of ~10 kN) that module B filters.
    * pad readings, when present, finite and within ``[0, MAX_PAD_VALUE]``

    Raises
    ------
    ValueError
        With a message naming the failed check and the offending frame range.
    """
    if not isinstance(session, Session):
        raise TypeError("validate() expects a Session")
    t = session.timestamps
    dt = np.diff(t)
    if np.any(dt <= 0):
        bad = int(np.argmax(dt <= 0))
        raise ValueError(f"{session.id}: timestamps not strictly increasing at frame {bad}")
    max_gap = max_gap_frames / session.sample_rate_hz
    if np.any(dt > max_gap):
        bad = int(np.argmax(dt > max_gap))
        raise ValueError(f"{session.id}: gap of {dt[bad]:.2f}s at frame {bad} exceeds {max_gap:.2f}s")
    if session.duration_s < MIN_DURATION_S:
        raise ValueError(f"{session.id}: duration {session.duration_s:.1f}s below {MIN_DURATION_S}s")

    def _finite(name: str, arr: np.ndarray | None) -> None:
        if arr is not None and not np.isfinite(arr).all():
            frames = np.where(~np.isfinite(arr).reshape(arr.shape[0], -1).all(axis=1))[0]
            raise ValueError(f"{session.id}: non-finite {name} in frames {frames[0]}..{frames[-1]}")

    _finite("finger_positions", session.finger_positions)
    _finite("finger_orientations", session.finger_orientations)
    _finite("finger_forces", session.finger_forces)
    if session.finger_orientations is not None:
        norms = np.linalg.norm(session.finger_orientations, axis=-1)
        if np.any(np.abs(norms - 1.0) > 0.05):
            bad = int(np.argmax(np.abs(norms - 1.0) > 0.05))
            raise ValueError(f"{session.id}: orientation quaternion not unit norm near frame {bad // N_FINGERS}")
    if session.readings is not None:
        _finite("readings", session.readings)
        lo, hi = float(session.readings.min()), float(session.readings.max())
        if lo < 0 or hi > MAX_PAD_VALUE:
            raise ValueError(f"{session.id}: pad readings outside [0, {MAX_PAD_VALUE}] (min {lo:.3g}, max {hi:.3g})")
    return session


def _cache_paths(session_id: str, processed_dir: Path) -> tuple[Path, Path]:
    return processed_dir / f"{session_id}.parquet", processed_dir / f"{session_id}.json"


def _session_to_frame(session: Session) -> pd.DataFrame:
    cols: dict[str, np.ndarray] = {"time_s": session.timestamps}
    for f, name in enumerate(("L", "R")):
        for k, ax in enumerate("xyz"):
            cols[f"{name}_pos_{ax}"] = session.finger_positions[:, f, k]
        for k, q in enumerate("wxyz"):
            cols[f"{name}_quat_{q}"] = session.finger_orientations[:, f, k]
        cols[f"{name}_force"] = session.finger_forces[:, f]
    df = pd.DataFrame(cols)
    if session.readings is not None:
        pad = pd.DataFrame(session.readings.astype(np.float32), columns=[f"pad_{i:04d}" for i in range(session.n_sensors)])
        df = pd.concat([df, pad], axis=1)
    return df


def _frame_to_arrays(df: pd.DataFrame) -> dict[str, np.ndarray | None]:
    n = len(df)
    pos = np.stack([df[[f"{nm}_pos_{ax}" for ax in "xyz"]].to_numpy() for nm in ("L", "R")], axis=1)
    quat = np.stack([df[[f"{nm}_quat_{q}" for q in "wxyz"]].to_numpy() for nm in ("L", "R")], axis=1)
    force = np.stack([df[f"{nm}_force"].to_numpy() for nm in ("L", "R")], axis=1)
    pad_cols = [c for c in df.columns if c.startswith("pad_")]
    readings = df[pad_cols].to_numpy(dtype=np.float64) if pad_cols else None
    assert pos.shape == (n, N_FINGERS, 3)
    return {
        "timestamps": df["time_s"].to_numpy(),
        "finger_positions": pos,
        "finger_orientations": quat,
        "finger_forces": force,
        "readings": readings,
    }


def ingest(raw_path: str | Path, metadata_path: str | Path, processed_dir: str | Path, max_gap_frames: float = MAX_GAP_FRAMES) -> Session:
    """Parse, validate and cache one raw file.

    Pipeline: :func:`load_metadata` -> :func:`parse_session` -> :func:`validate`
    -> write ``<processed_dir>/<session_id>.parquet`` (arrays) and
    ``<processed_dir>/<session_id>.json`` (scalar fields).

    The metadata row is matched by ``raw_file`` (filename) first, then by the
    session id derived from the filename.

    Returns
    -------
    Session
        The validated session that was cached.

    Raises
    ------
    KeyError
        The raw file has no row in metadata.
    """
    raw_path = Path(raw_path)
    processed_dir = Path(processed_dir)
    meta = load_metadata(metadata_path)
    rows = meta[meta["raw_file"] == raw_path.name]
    if rows.empty:
        sid = session_id_from_filename(raw_path)
        if sid not in meta.index:
            raise KeyError(f"{raw_path.name}: no row in {Path(metadata_path).name} (by raw_file or session_id {sid})")
        row = meta.loc[sid]
    else:
        row = rows.iloc[0]
    participant = Participant(row["participant_id"], row["role"], row["experience_level"])
    session = parse_session(raw_path, participant, session_id=row["session_id"], date=row["date"])
    validate(session, max_gap_frames)

    processed_dir.mkdir(parents=True, exist_ok=True)
    pq_path, json_path = _cache_paths(session.id, processed_dir)
    _session_to_frame(session).to_parquet(pq_path, index=False)
    json_path.write_text(
        json.dumps(
            {
                "id": session.id,
                "participant": {"id": participant.id, "role": participant.role, "experience_level": participant.experience_level},
                "date": session.date.isoformat() if session.date else None,
                "sample_rate_hz": session.sample_rate_hz,
                "n_frames": session.n_frames,
                "n_sensors": session.n_sensors,
                "duration_s": session.duration_s,
                "source_file": session.source_file,
                "notes": str(row.get("notes", "")),
                "layout": "LayoutV1" if session.readings is not None else None,
            },
            indent=2,
        )
    )
    return session


def load_session(session_id: str, processed_dir: str | Path) -> Session:
    """Load a previously ingested session from the parquet cache.

    Raises
    ------
    FileNotFoundError
        No cache entry for ``session_id``; call :func:`ingest` first.
    """
    pq_path, json_path = _cache_paths(session_id, Path(processed_dir))
    if not pq_path.is_file() or not json_path.is_file():
        raise FileNotFoundError(f"no cache for session {session_id!r} in {processed_dir}; run ingest() first")
    meta = json.loads(json_path.read_text())
    arrays = _frame_to_arrays(pd.read_parquet(pq_path))
    p = meta["participant"]
    return Session(
        id=meta["id"],
        participant=Participant(p["id"], p["role"], p["experience_level"]),
        date=_date.fromisoformat(meta["date"]) if meta.get("date") else None,
        sample_rate_hz=meta["sample_rate_hz"],
        layout=LayoutV1() if arrays["readings"] is not None else None,
        source_file=meta.get("source_file"),
        **arrays,
    )


def load_session_meta(session_id: str, processed_dir: str | Path) -> dict:
    """The scalar fields of a cached session (cheap: no arrays loaded)."""
    _, json_path = _cache_paths(session_id, Path(processed_dir))
    if not json_path.is_file():
        raise FileNotFoundError(f"no cache for session {session_id!r} in {processed_dir}")
    return json.loads(json_path.read_text())


def list_sessions(metadata_path: str | Path, processed_dir: str | Path) -> list[dict]:
    """List every session in metadata with whether it has been ingested.

    Returns
    -------
    list of dict
        One entry per metadata row: ``session_id, participant_id, role,
        experience_level, date, raw_file, notes, ingested`` (bool) plus, for
        ingested sessions, the cached scalars (``sample_rate_hz, n_frames,
        n_sensors, duration_s``). Never loads the arrays.
    """
    meta = load_metadata(metadata_path)
    processed_dir = Path(processed_dir)
    out: list[dict] = []
    for sid, row in meta.iterrows():
        entry = {k: row[k] for k in METADATA_COLUMNS}
        entry["date"] = row["date"] if isinstance(row["date"], _date) else None  # pandas turns None into NaN
        pq_path, json_path = _cache_paths(sid, processed_dir)
        entry["ingested"] = pq_path.is_file() and json_path.is_file()
        if entry["ingested"]:
            cached = json.loads(json_path.read_text())
            for k in ("sample_rate_hz", "n_frames", "n_sensors", "duration_s"):
                entry[k] = cached[k]
        out.append(entry)
    return out
