"""Reading data files. This is the only module that knows the raw column names."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .errors import DataError
from .model import Dataset, Examination, Geometry, PadRecording, Participant, SensorLayout, Surface

# Our name -> column name in the recording CSV. Edit this when the real files arrive.
COLUMN_MAP = {
    "t": "Time",
    "x1": "X1", "y1": "Y1", "z1": "Z1", "f1": "Force1",     # left index finger
    "x2": "X2", "y2": "Y2", "z2": "Z2", "f2": "Force2",     # right index finger
}

# Column names in exams.csv and participants.csv.
EXAMS_COLUMNS = {"file": "file", "participant_id": "participant_id", "exam": "exam", "mode": "mode",
                 "pad_file": "pad_file"}

# Array names inside a pressure pad .npz file.
PAD_ARRAYS = {"time": "time", "frames": "frames"}
PARTICIPANT_COLUMNS = {"participant_id": "participant_id", "experience_level": "experience_level",
                       "job_title": "job_title", "years_of_practice": "years_of_practice"}


def load_recording(path: Path | str) -> pd.DataFrame:
    """Read one recording CSV and return it with our column names."""
    path = Path(path)
    if not path.is_file():
        raise DataError(f"The file '{path.name}' could not be found.",
                        "Check it has not been moved or renamed.")
    try:
        raw = pd.read_csv(path)
    except Exception as exc:
        raise DataError(f"'{path.name}' could not be read as a CSV file.",
                        "Check it is a table with a header row.") from exc

    raw.columns = [str(c).strip() for c in raw.columns]
    missing = [c for c in COLUMN_MAP.values() if c not in raw.columns]
    if missing:
        raise DataError(f"'{path.name}' is missing the column(s): {', '.join(missing)}.",
                        "If the files use different names, update COLUMN_MAP in api/loader.py.")

    df = raw[list(COLUMN_MAP.values())].copy()
    df.columns = list(COLUMN_MAP.keys())

    # text in a number column becomes NaN and that row is dropped
    df = df.apply(pd.to_numeric, errors="coerce").dropna()
    df = df.sort_values("t").drop_duplicates("t").reset_index(drop=True)

    if len(df) < config.MIN_ROWS:
        raise DataError(f"'{path.name}' has fewer than {config.MIN_ROWS} usable rows.",
                        "The recording may be empty or cut short.")
    return df


def load_geometry(folder: Path) -> Geometry:
    """Breast and lump positions. Falls back to the built-in values if there is no file."""
    path = folder / config.GEOMETRY_FILE
    if not path.is_file():
        return Geometry.default()
    try:
        return Geometry.from_dict(json.loads(path.read_text()))
    except Exception as exc:
        raise DataError(f"'{config.GEOMETRY_FILE}' could not be understood.",
                        "Delete it to use the built-in geometry, or fix the file.") from exc


def load_surface(folder: Path) -> Surface | None:
    """The 3D surface is optional, so a missing or broken file gives None."""
    try:
        with np.load(folder / config.SURFACE_FILE) as d:
            body = d["body"].astype(bool) if "body" in d else None
            return Surface(d["x"].astype(float), d["z"].astype(float), d["height"].astype(float), body)
    except Exception:
        return None


def find_pad(folder: Path, stem: str, named: str = "") -> Path | None:
    """The pad file for a recording, or None. Pad data is optional."""
    candidates = [folder / named] if named else []
    candidates.append(folder / config.PAD_DIR / (stem + config.PAD_SUFFIX))
    candidates.append(folder / (stem + config.PAD_SUFFIX))
    for path in candidates:
        if path.is_file():
            return path
    return None


def load_pad(path: Path | str, layout: SensorLayout) -> PadRecording:
    """Read one pressure pad file and check it matches the sensor layout."""
    path = Path(path)
    try:
        with np.load(path) as d:
            time = np.asarray(d[PAD_ARRAYS["time"]], float)
            frames = np.asarray(d[PAD_ARRAYS["frames"]])
    except Exception as exc:
        raise DataError(f"The pressure pad file '{path.name}' could not be read.",
                        "The examination can still be viewed without it.") from exc

    if frames.ndim != 3 or frames.shape[1:] != (layout.rows, layout.cols):
        found = " x ".join(str(n) for n in frames.shape[1:]) or "no"
        raise DataError(f"'{path.name}' has {found} sensors but the pad layout is {layout.rows} x {layout.cols}.",
                        "Check the pressure_pad section of geometry.json.")
    if len(time) != len(frames) or len(time) < config.MIN_ROWS:
        raise DataError(f"'{path.name}' has {len(frames)} frames but {len(time)} time stamps.",
                        "The file may be cut short.")
    if (np.diff(time) <= 0).any():
        raise DataError(f"The time stamps in '{path.name}' are not in order.",
                        "The file may be damaged.")

    # a gap much longer than the usual step means frames were dropped
    step = np.diff(time)
    usual = np.median(step)
    missing = int(np.round(step[step > 1.5 * usual] / usual - 1).sum())
    return PadRecording(time, np.clip(frames, 0, 255).astype(np.uint8), missing)


def _read_table(path: Path) -> pd.DataFrame | None:
    if not path.is_file():
        return None
    try:
        return pd.read_csv(path, dtype=str).fillna("")
    except Exception:
        return None


def _participants(folder: Path) -> dict[str, Participant]:
    table = _read_table(folder / config.PARTICIPANTS_FILE)
    c = PARTICIPANT_COLUMNS
    if table is None or c["participant_id"] not in table.columns:
        return {}
    people = {}
    for _, row in table.iterrows():
        years = pd.to_numeric(row.get(c["years_of_practice"], ""), errors="coerce")
        people[row[c["participant_id"]]] = Participant(
            participant_id=row[c["participant_id"]],
            experience_level=(row.get(c["experience_level"], "") or "unknown").lower(),
            job_title=row.get(c["job_title"], ""),
            years_of_practice=None if pd.isna(years) else float(years))
    return people


def _id_from_name(stem: str) -> tuple[str, int | None]:
    """'SYN03_2' gives ('SYN03', 2). A name without a number gives (name, None)."""
    m = re.fullmatch(r"(.+?)_(\d+)", stem)
    return (m.group(1), int(m.group(2))) if m else (stem, None)


def _make_exam(path: Path, people: dict[str, Participant], folder: Path, info: dict | None = None) -> Examination:
    pid, number = _id_from_name(path.stem)
    mode = config.MODE_BY_EXAM_NUMBER.get(number, "unknown")
    if info:
        pid = info.get("participant_id") or pid
        if str(info.get("exam", "")).isdigit():
            number = int(info["exam"])
        mode = (info.get("mode") or mode).lower()
    return Examination(exam_id=path.stem, path=path, samples=load_recording(path),
                       participant=people.get(pid, Participant(pid)), exam_number=number, mode=mode,
                       pad_path=find_pad(folder, path.stem, (info or {}).get("pad_file", "")))


def load_dataset(folder: Path | str) -> Dataset:
    """Load every recording in a folder. Bad files are skipped and listed in problems."""
    folder = Path(folder)
    if not folder.is_dir():
        raise DataError(f"The folder '{folder.name}' could not be found.",
                        "Choose a folder that contains the recording CSV files.")
    people = _participants(folder)
    rec_dir = folder / config.RECORDINGS_DIR
    if not rec_dir.is_dir():
        rec_dir = folder

    # exams.csv is optional and overrides what the file name tells us
    info_by_file = {}
    exams_table = _read_table(folder / config.EXAMS_FILE)
    if exams_table is not None and EXAMS_COLUMNS["file"] in exams_table.columns:
        for _, row in exams_table.iterrows():
            name = Path(row[EXAMS_COLUMNS["file"]]).name
            info_by_file[name] = {k: row.get(v, "") for k, v in EXAMS_COLUMNS.items()}

    skip = {config.EXAMS_FILE, config.PARTICIPANTS_FILE}
    files = sorted(p for p in rec_dir.glob("*.csv") if p.name not in skip)
    if not files:
        raise DataError(f"No recording CSV files were found in '{folder.name}'.",
                        f"Put the recordings in the folder or in its '{config.RECORDINGS_DIR}' subfolder.")

    exams, problems = [], []
    for path in files:
        try:
            exams.append(_make_exam(path, people, folder, info_by_file.get(path.name)))
        except DataError as err:
            problems.append(str(err))
    if not exams:
        raise DataError("None of the CSV files in this folder could be used.",
                        "First problem: " + problems[0])
    return Dataset(folder, exams, load_geometry(folder), load_surface(folder), problems)
