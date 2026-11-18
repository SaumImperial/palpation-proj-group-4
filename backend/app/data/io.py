"""Module A entry points: raw files in, validated :class:`Session` objects out.

Raw format (confirmed from the SiMMS recordings, see this package's README):
headerless CSV, one row per frame at ~12 Hz. Columns are
``time_s, L_pos(3), L_quat(4), L_force, R_pos(3), R_quat(4), R_force`` (17
tracker columns) followed, in later recordings, by 2288 pressure pad columns
(44 rows x 52 cols, row-major). Early recordings leave the pad columns empty
or omit them entirely.

Everything below is still a stub (``NotImplementedError``). The signatures and
docstrings are the contract; fill in the bodies on ``feature/data``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .models import Participant, Session

N_TRACKER_COLUMNS = 17
N_PAD_COLUMNS = 2288


def parse_session(
    path: str | Path,
    participant: Participant,
    session_id: str | None = None,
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

    Returns
    -------
    Session
        ``timestamps`` from column 0; ``finger_positions``, ``finger_orientations``
        and ``finger_forces`` from columns 1..16; ``readings`` from the 2288 pad
        columns, or ``None`` when they are absent or empty. ``sample_rate_hz`` is
        the median of ``1 / diff(timestamps)``. The ``date`` comes from the
        filename when present (``IDxxx_ DD-MM-YYYY HH-MM.csv``), else from metadata.

    Raises
    ------
    FileNotFoundError, ValueError
        Missing file, or a column count that is neither 17 nor 17 + 2288.
    """
    raise NotImplementedError("parse_session: implement on feature/data")


def load_metadata(path: str | Path) -> pd.DataFrame:
    """Load ``data/metadata.csv``, the single source of truth for labels.

    Expected columns: ``session_id, participant_id, role, experience_level,
    date, raw_file`` plus optional free-text ``notes``. One row per session.

    Returns
    -------
    pandas.DataFrame
        Indexed by ``session_id``, with ``date`` parsed to ``datetime.date``.

    Raises
    ------
    ValueError
        Missing required columns or duplicate ``session_id`` values.
    """
    raise NotImplementedError("load_metadata: implement on feature/data")


def validate(session: Session) -> Session:
    """Check a parsed session and return it unchanged if it passes.

    Checks beyond what the :class:`Session` constructor already enforces:
    finite values, timestamps strictly increasing with no gap larger than
    ``5 / sample_rate_hz``, forces non-negative after sign convention, pad
    readings within the ADC range, duration above a minimum.

    Raises
    ------
    ValueError
        With a message naming the failed check and the offending frame range.
    """
    raise NotImplementedError("validate: implement on feature/data")


def ingest(raw_path: str | Path, metadata_path: str | Path, processed_dir: str | Path) -> Session:
    """Parse, validate and cache one raw file.

    Pipeline: :func:`load_metadata` -> :func:`parse_session` -> :func:`validate`
    -> write ``<processed_dir>/<session_id>.parquet`` (arrays) and
    ``<processed_dir>/<session_id>.json`` (scalar fields).

    Returns
    -------
    Session
        The validated session that was cached.
    """
    raise NotImplementedError("ingest: implement on feature/data")


def load_session(session_id: str, processed_dir: str | Path) -> Session:
    """Load a previously ingested session from the parquet cache.

    Raises
    ------
    FileNotFoundError
        No cache entry for ``session_id``; call :func:`ingest` first.
    """
    raise NotImplementedError("load_session: implement on feature/data")


def list_sessions(metadata_path: str | Path, processed_dir: str | Path) -> list[dict]:
    """List every session in metadata with whether it has been ingested.

    Returns
    -------
    list of dict
        One entry per metadata row: ``session_id, participant_id, role,
        experience_level, date, raw_file, ingested`` (bool). Never loads
        the arrays, so it is cheap enough to call on every ``GET /sessions``.
    """
    raise NotImplementedError("list_sessions: implement on feature/data")
