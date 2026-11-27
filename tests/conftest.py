"""Shared test fixtures. The real recordings are not in git, so the tests make small synthetic ones.

A synthetic recording: 8 s of rest (the raw loader zeroes the force on this), then the left index
finger presses its way across the right breast in rows, one press a second; the right finger rests.
"""

from __future__ import annotations

import os
import socket
import threading
import time
from pathlib import Path

import numpy as np
import pytest

# keep the app away from the real data/ folder and switch sign-in off, before anything imports api
os.environ.setdefault("PALPATION_AUTH", "0")

RATE_HZ = 12.0
REST_S = 8.0


def make_recording(seconds: float = 40.0, seed: int = 0) -> np.ndarray:
    """Rows of the 17 recording columns: t, left (x y z, 4 orientation, force), right (same)."""
    rng = np.random.default_rng(seed)
    t = np.arange(0, seconds, 1 / RATE_HZ)
    n = len(t)
    rows = np.zeros((n, 17))
    rows[:, 0] = t
    # left finger: a raster over the right breast (centre x=16, z=-112 in the built-in geometry)
    k = np.clip((t - REST_S), 0, None)
    rows[:, 1] = -30 + 12 * np.floor(k / 6.0) % 90           # x: next row every 6 s
    rows[:, 2] = 60.0                                        # y
    rows[:, 3] = -160 + (k % 6.0) / 6.0 * 100                # z: sweep across the breast
    rows[:, 4] = 1.0                                         # orientation (unused)
    pressing = (t >= REST_S) & ((t % 1.0) < 0.5)
    rows[:, 8] = np.where(pressing, 1.0, 0.0) + rng.normal(0, 0.01, n)
    # right finger: resting off to the side
    rows[:, 9:12] = [150.0, 40.0, 0.0]
    rows[:, 12] = 1.0
    rows[:, 16] = rng.normal(0, 0.01, n)
    return rows


def write_csv(path: Path, rows: np.ndarray, rounded: bool = False) -> Path:
    """Save like the lab's files: no header. `rounded` mimics the copies kept to 3 significant figures."""
    fmt = "%.2E" if rounded else "%.6f"
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savetxt(path, rows, delimiter=",", fmt=fmt)
    return path


@pytest.fixture
def recording() -> np.ndarray:
    return make_recording()


@pytest.fixture
def data_folder(tmp_path: Path) -> Path:
    """A data folder laid out like data/: two subjects in "raw data", a rounded filtered copy of one
    of them, a transcript and a participants.csv with TODOs."""
    folder = tmp_path / "data"
    a, b = make_recording(40, seed=1), make_recording(30, seed=2)
    write_csv(folder / "raw data" / "ID101.csv", a)
    write_csv(folder / "raw data" / "ID102 09-09-2021 12-36.csv", b)
    write_csv(folder / "high force filtered" / "ID101_filtered.csv", a[int(REST_S * RATE_HZ):], rounded=True)
    (folder / "events.csv").write_text(
        "subject,sensor_time_s,video_time_s,event,side,location,note,timing\n"
        "ID101,12.0,2.0,exam_start,R,,starts with right breast,word\n"
        "ID101,20.5,10.5,lump_reported,R,upper outer,'a lump here',word\n")
    (folder / "participants.csv").write_text(
        "# TODO: fill in with the lab\nparticipant_id,experience_level,job_title,years_of_practice\n"
        "ID101,senior,TODO,TODO\nID102,TODO,TODO,TODO\n")
    return folder


@pytest.fixture(scope="session")
def api_url(tmp_path_factory) -> str:
    """The real FastAPI app on a free local port, serving a synthetic data folder (with one video)."""
    import uvicorn

    folder = tmp_path_factory.mktemp("served") / "data"
    write_csv(folder / "raw data" / "ID201.csv", make_recording(40, seed=3))
    write_csv(folder / "raw data" / "ID202.csv", make_recording(35, seed=4))
    (folder / "videos").mkdir(parents=True)
    (folder / "videos" / "ID201.mp4").write_bytes(bytes(range(256)) * 40)     # not a real video; only bytes are checked
    (folder / "videos.csv").write_text("subject,video_file,video_offset_s\nID201,ID201.mp4,-5.0\n")
    os.environ["PALPATION_DATA_DIR"] = str(folder)

    from api import config
    config.DATA_DIR = folder
    config.MODEL_DIR = folder / "model"
    config.VIDEOS_DIR = folder / "videos"
    from api.index import app

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/api/py"
    server.should_exit = True
    thread.join(timeout=5)
