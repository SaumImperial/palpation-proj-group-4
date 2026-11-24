"""Runtime settings for the backend, read from environment variables.

Nothing here is read at import time except the repository paths, so tests can
switch fake mode on and off with ``monkeypatch.setenv``.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

_TRUE_VALUES = {"1", "true", "yes", "on"}


def fake_mode_enabled() -> bool:
    """Return True when the backend must serve synthetic data.

    Set ``FAKE_DATA=1`` to enable. In fake mode every endpoint returns
    correctly shaped random data for 14 sessions and never touches ``data/``.
    """
    return os.environ.get("FAKE_DATA", "0").strip().lower() in _TRUE_VALUES


def data_dir() -> Path:
    """Root of the data folder (``data/`` in the repo unless PALPATION_DATA_DIR is set)."""
    return Path(os.environ.get("PALPATION_DATA_DIR", REPO_ROOT / "data"))


def raw_dir() -> Path:
    return data_dir() / "raw"


def processed_dir() -> Path:
    return data_dir() / "processed"


def metadata_csv() -> Path:
    return data_dir() / "metadata.csv"


def lumps_csv() -> Path:
    return data_dir() / "lumps.csv"


def model_mesh_json() -> Path:
    """Decimated breast model in the tracker frame, written by scripts/make_mesh.py."""
    return data_dir() / "model" / "breast_mesh.json"


def session_offsets_json() -> Path:
    """Per-session model shifts fitted by scripts/fit_session_offsets.py (optional)."""
    return data_dir() / "model" / "session_offsets.json"


def videos_dir() -> Path:
    """Session videos (gitignored); referenced by metadata.csv's video_file column."""
    return data_dir() / "videos"


def users_json() -> Path:
    """Login users (``scripts/add_user.py``); gitignored."""
    return data_dir() / "users.json"


def layout_v1_csv() -> Path:
    return data_dir() / "layout_v1.csv"


def cors_origins() -> list[str]:
    """Origins allowed to call the API; the Next.js dev server by default (same-origin via its rewrite, so rarely needed)."""
    raw = os.environ.get("PALPATION_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return [o.strip() for o in raw.split(",") if o.strip()]
