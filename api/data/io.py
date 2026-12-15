"""Module A (data layer): reading files. This is the ONLY module that knows the raw column layout.

The study CSVs have no header row, so columns are found by position
(see readme.txt from the customer and REAL_DATA_REPORT.md). Everything else
uses the standard names on the left of COLUMN_POSITIONS.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..errors import DataError
from .models import Dataset, Examination, Geometry, PadRecording, Participant, SensorLayout, Surface

# standard name -> column number in the recording CSV (from the customer's readme.txt)
COLUMN_POSITIONS = {
    "t": 0,
    "x1": 1, "y1": 2, "z1": 3, "f1": 8,         # 1 = left index finger
    "x2": 9, "y2": 10, "z2": 11, "f2": 16,      # 2 = right index finger
}
# orientation quaternions; not used yet, kept for later
ORIENTATION_POSITIONS = {**{f"o1{k}": 3 + k for k in (1, 2, 3, 4)}, **{f"o2{k}": 11 + k for k in (1, 2, 3, 4)}}
N_CORE_COLUMNS = 17
PAD_FIRST_COLUMN = 17          # pad values follow, one row of the sensor grid after another

# column names in the optional exams.csv and participants.csv
EXAMS_COLUMNS = {"file": "file", "participant_id": "participant_id", "exam": "exam", "mode": "mode"}
PARTICIPANT_COLUMNS = {"participant_id": "participant_id", "experience_level": "experience_level",
                       "job_title": "job_title", "years_of_practice": "years_of_practice"}


# one recording
def _read_core(path: Path) -> pd.DataFrame:
    """The time, position, orientation and force columns with standard names, sorted by time."""
    if not path.is_file():
        raise DataError(f"The file '{path.name}' could not be found.",
                        "Check it has not been moved or renamed.")
    try:
        raw = pd.read_csv(path, header=None, usecols=range(N_CORE_COLUMNS), dtype=str,
                          keep_default_na=False, skip_blank_lines=True)
    except Exception as exc:
        raise DataError(f"'{path.name}' could not be read as a recording.",
                        f"Each row should start with {N_CORE_COLUMNS} numbers separated by commas.") from exc
    cols = {**COLUMN_POSITIONS, **ORIENTATION_POSITIONS}
    df = raw[list(cols.values())].apply(pd.to_numeric, errors="coerce")
    df.columns = list(cols.keys())
    return df.dropna(subset=list(COLUMN_POSITIONS)).sort_values("t", kind="stable").reset_index(drop=True)


def _rounding(values: np.ndarray, digits: int = config.ROUNDED_DIGITS) -> np.ndarray:
    """Largest error from rounding each value to `digits` significant figures (half a unit in the last place)."""
    mag = np.floor(np.log10(np.where(values != 0, np.abs(values), 1.0)))
    return 0.5 * 10.0 ** (mag - (digits - 1)) * 1.001 + 1e-12


# columns copied back from the raw file; forces stay as the filtered file has them (spikes removed, zeroed)
RESTORED = ["t", "x1", "y1", "z1", "x2", "y2", "z2", *ORIENTATION_POSITIONS]
MATCHED = ["t", "x1", "y1", "z1", "x2", "y2", "z2"]


def restore_precision(rounded: pd.DataFrame, raw: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Give a file saved with too few digits its exact times and positions back from the raw recording.

    The filtered files are the raw rows minus some removed ones, so each filtered row is the next raw
    row whose values round to it. Returns the repaired table and how many rows found no match
    (their times are spread evenly instead)."""
    out = rounded.copy()
    a, b = rounded[MATCHED].to_numpy(float), raw[MATCHED].to_numpy(float)
    tol = _rounding(a)
    match = np.full(len(a), -1)
    j = 0
    for i in range(len(a)):
        k, stop = j, min(len(b), j + config.RESTORE_SEARCH_ROWS)
        while k < stop and not (np.abs(b[k] - a[i]) <= tol[i]).all():
            k += 1
        if k < stop:
            match[i], j = k, k + 1
    ok = match >= 0
    for col in RESTORED:
        out.loc[ok, col] = raw[col].to_numpy()[match[ok]]
    if not ok.all():
        out = spread_repeated_times(out)
    return out, int((~ok).sum())


def spread_repeated_times(df: pd.DataFrame) -> pd.DataFrame:
    """Rows that share a rounded time stamp are spread evenly up to the next time stamp."""
    t = df["t"].to_numpy(float).copy()
    starts = np.flatnonzero(np.r_[True, t[1:] != t[:-1]])
    ends = np.r_[starts[1:], len(t)]
    for a, b in zip(starts, ends):
        if b - a > 1:
            nxt = t[b] if b < len(t) else t[a] + (b - a) / config.SAMPLE_RATE_HZ
            t[a:b] = t[a] + (nxt - t[a]) * np.arange(b - a) / (b - a)
    out = df.copy()
    out["t"] = t
    return out


def load_recording(path: Path | str, raw_path: Path | None = None, notes: list[str] | None = None) -> pd.DataFrame:
    """Read one recording with standard column names.

    Some filtered copies were saved with only three significant figures, so many rows share a time
    stamp. Their exact times and positions are then restored from the raw file (`raw_path`), or,
    without one, repeated times are spread evenly. What was done is added to `notes`."""
    path = Path(path)
    df = _read_core(path)
    if len(df) < config.MIN_ROWS:
        raise DataError(f"'{path.name}' has fewer than {config.MIN_ROWS} usable rows.",
                        "The recording may be empty or cut short.")

    if df["t"].duplicated().mean() > config.MAX_DUPLICATE_TIMES:
        if raw_path is not None and raw_path.is_file():
            df, missed = restore_precision(df, _read_core(raw_path))
            note = f"'{path.name}' was saved with rounded numbers; exact times and positions were taken from '{raw_path.name}'"
            note += f" ({missed} rows had no match and were spaced evenly)." if missed else "."
        else:
            df = spread_repeated_times(df)
            note = (f"'{path.name}' was saved with rounded numbers and has no raw file to restore them from; "
                    "repeated time stamps were spaced evenly.")
        if notes is not None:
            notes.append(note)
    return df.loc[~df["t"].duplicated()].reset_index(drop=True)


def has_pad_columns(path: Path) -> bool:
    """True if the first row carries numbers after the finger columns."""
    try:
        with open(path, errors="ignore") as fh:
            first = fh.readline().split(",")
    except OSError:
        return False
    if len(first) <= PAD_FIRST_COLUMN:
        return False
    try:
        float(first[PAD_FIRST_COLUMN])
        return True
    except ValueError:
        return False


def load_pad(path: Path | str, layout: SensorLayout) -> PadRecording:
    """Read the pressure-pad columns of one recording and check they match the sensor layout."""
    path = Path(path)
    n = layout.n_sensors
    try:
        raw = pd.read_csv(path, header=None, usecols=[0, *range(PAD_FIRST_COLUMN, PAD_FIRST_COLUMN + n)],
                          dtype=np.float32, skip_blank_lines=True)
    except ValueError as exc:
        raise DataError(f"'{path.name}' does not have {n} pad columns after the finger data.",
                        "Check the pressure_pad section of geometry.json, or use a version that has pad data.") from exc
    except Exception as exc:
        raise DataError(f"The pressure-pad columns of '{path.name}' could not be read.",
                        "The examination can still be reviewed without them.") from exc

    raw = raw.dropna(subset=[0]).sort_values(0, kind="stable")
    raw = raw.loc[~raw[0].duplicated()]
    time = raw[0].to_numpy(float)
    values = raw.drop(columns=0).to_numpy(np.float32)
    if len(time) < config.MIN_ROWS or np.isnan(values).all():
        raise DataError(f"The pad columns of '{path.name}' are empty.",
                        "Use a version that has pad data, for example the moving-average files.")
    frames = np.nan_to_num(values, nan=0.0).reshape(len(time), layout.rows, layout.cols)

    step = np.diff(time)
    usual = float(np.median(step)) if len(step) else 0.0
    missing = int(np.round(step[step > 1.5 * usual] / usual - 1).sum()) if usual > 0 else 0
    return PadRecording(time, np.clip(frames, 0, None), missing)


# folder layout
def default_data_folder() -> Path:
    return config.DATA_DIR


def version_label(version: str) -> str:
    return config.VERSIONS[version][1]


def version_of_folder(folder: Path) -> str | None:
    """'raw', 'hff' or 'maf' if the folder is one of the customer's version folders."""
    for key, (name, _) in config.VERSIONS.items():
        if folder.name.lower() == name.lower():
            return key
    return None


def _resolve(folder: Path, version: str) -> tuple[Path, Path, str]:
    """(data root, folder holding the CSVs, version) for whatever folder the user picked."""
    picked = version_of_folder(folder)
    if picked:                                         # the user chose a version folder directly
        root = folder.parent.parent if folder.parent.name == config.VERSIONS_PARENT else folder.parent
        return root, folder, picked
    inside_parent = folder.name == config.VERSIONS_PARENT   # the user picked the "Backup" folder itself
    for root, parent in ((folder, folder / config.VERSIONS_PARENT), (folder.parent if inside_parent else folder, folder)):
        candidate = parent / config.VERSIONS[version][0]
        if candidate.is_dir():
            return root, candidate, version
    return folder, folder, version                     # a plain folder of CSVs


def available_versions(folder: Path | str) -> list[str]:
    """Which of the three versions exist for this folder."""
    folder = Path(folder)
    found = []
    for key, (name, _) in config.VERSIONS.items():
        if version_of_folder(folder) == key or any(
                (parent / name).is_dir() for parent in (folder / config.VERSIONS_PARENT, folder, folder.parent)):
            found.append(key)
    return found


TODO_VALUES = {"todo", "tbc", "?"}


def _read_table(path: Path) -> pd.DataFrame | None:
    """An optional CSV in the data folder. Lines starting with # are comments, and a TODO (or TBC, ?)
    cell counts as not known yet, i.e. empty."""
    if not path.is_file():
        return None
    try:
        table = pd.read_csv(path, dtype=str, comment="#", skip_blank_lines=True).fillna("")
    except Exception:
        return None
    table.columns = [c.strip() for c in table.columns]
    return table.apply(lambda col: col.map(lambda v: "" if v.strip().lower() in TODO_VALUES else v.strip()))


def _participants(folder: Path) -> dict[str, Participant]:
    table = _read_table(folder / config.PARTICIPANTS_FILE)
    c = PARTICIPANT_COLUMNS
    if table is None or c["participant_id"] not in table.columns:
        return {}
    out = {}
    for _, row in table.iterrows():
        years = pd.to_numeric(row.get(c["years_of_practice"], ""), errors="coerce")
        if not row[c["participant_id"]]:
            continue
        out[row[c["participant_id"]]] = Participant(
            participant_id=row[c["participant_id"]],
            experience_level=(row.get(c["experience_level"], "") or "unknown").lower(),
            job_title=row.get(c["job_title"], ""),
            years_of_practice=None if pd.isna(years) else float(years))
    return out


def _exam_info(folder: Path) -> dict[str, dict]:
    """Optional exams.csv rows, keyed by subject ID."""
    table = _read_table(folder / config.EXAMS_FILE)
    if table is None or EXAMS_COLUMNS["file"] not in table.columns:
        return {}
    out = {}
    for _, row in table.iterrows():
        sid = subject_id(Path(row[EXAMS_COLUMNS["file"]]).name)
        if sid:
            out[sid] = {k: row.get(v, "") for k, v in EXAMS_COLUMNS.items()}
    return out


def subject_id(file_name: str) -> str | None:
    """'ID003_ 08-09-2021 13-55.csv' -> 'ID003'. None if the name is not a recording."""
    m = re.match(config.SUBJECT_PATTERN, file_name)
    return m.group(0) if m else None


def raw_sibling(root: Path, exam_id: str) -> Path | None:
    """The raw recording of the same subject, if the raw version folder is there."""
    name = config.VERSIONS["raw"][0]
    for folder in (root / name, root / config.VERSIONS_PARENT / name):
        if folder.is_dir():
            return next((p for p in sorted(folder.glob("*.csv")) if subject_id(p.name) == exam_id), None)
    return None


def _make_exam(path: Path, version: str, people: dict[str, Participant], info: dict | None = None,
               root: Path | None = None, notes: list[str] | None = None) -> Examination:
    sid = subject_id(path.name) or path.stem
    info = info or {}
    pid = info.get("participant_id") or sid
    number = int(info["exam"]) if str(info.get("exam", "")).isdigit() else None
    raw = raw_sibling(root, sid) if root is not None and version != "raw" else None
    return Examination(exam_id=sid, path=path, samples=load_recording(path, raw, notes),
                       participant=people.get(pid, Participant(pid)), exam_number=number,
                       mode=(info.get("mode") or "unknown").lower(),
                       pad_path=path if has_pad_columns(path) else None,
                       version=version, force_zeroed=config.FORCE_ZEROED.get(version, False))


def load_geometry(folder: Path) -> Geometry:
    path = folder / config.GEOMETRY_FILE
    if not path.is_file():
        return Geometry.default()
    try:
        return Geometry.from_dict(json.loads(path.read_text()))
    except Exception as exc:
        raise DataError(f"'{config.GEOMETRY_FILE}' could not be understood.",
                        "Delete it to use the built-in model geometry, or fix the file.") from exc


def load_surface(folder: Path) -> Surface | None:
    """The shaded model picture is optional: return None if the file is missing or broken."""
    for candidate in (folder / config.SURFACE_FILE, folder / "model" / config.SURFACE_FILE):
        try:
            with np.load(candidate) as d:
                body = d["body"].astype(bool) if "body" in d else None
                return Surface(d["x"].astype(float), d["z"].astype(float), d["height"].astype(float), body)
        except Exception:
            continue
    return None


def load_dataset(folder: Path | str, version: str = config.DEFAULT_VERSION) -> Dataset:
    """Load every recording of one version. Bad files are skipped and listed in `problems`."""
    folder = Path(folder)
    if not folder.is_dir():
        raise DataError(f"The folder '{folder}' could not be found.",
                        "Choose the folder that holds the study data (data/ in the repo).")
    root, rec_dir, version = _resolve(folder, version)
    people, info = _participants(root), _exam_info(root)

    files = sorted(rec_dir.glob("*.csv"))
    recordings = [p for p in files if subject_id(p.name)]
    if not recordings:
        raise DataError(f"No recording CSV files were found in '{rec_dir.name}'.",
                        "Recordings are named after the subject, for example ID002.csv.")

    exams, problems, notes = [], [], []
    for path in files:
        if not subject_id(path.name):
            problems.append(f"'{path.name}' is not named after a subject (IDxxx), so it was skipped.")
            continue
        try:
            exams.append(_make_exam(path, version, people, info.get(subject_id(path.name)), root, notes))
        except DataError as err:
            problems.append(str(err))
    if not exams:
        raise DataError("None of the CSV files in this folder could be used.", "First problem: " + problems[0])
    return Dataset(root, exams, load_geometry(root), load_surface(root), problems, notes)


def load_single(path: Path | str) -> Dataset:
    """Load one CSV as a one-examination dataset. Its folder name says which version it is."""
    path = Path(path)
    if not path.is_file():
        raise DataError(f"The file '{path.name}' could not be found.", "Check it has not been moved.")
    version = version_of_folder(path.parent) or config.DEFAULT_VERSION
    root = _resolve(path.parent, version)[0]
    notes: list[str] = []
    exam = _make_exam(path, version, _participants(root), _exam_info(root).get(subject_id(path.name) or ""), root, notes)
    return Dataset(root, [exam], load_geometry(root), load_surface(root), notes=notes)


# trainer notes (small JSON file kept beside the data)
def load_notes(folder: Path) -> dict[str, str]:
    try:
        return dict(json.loads((Path(folder) / config.NOTES_FILE).read_text()))
    except Exception:
        return {}


def save_notes(folder: Path, notes: dict[str, str]) -> None:
    try:
        (Path(folder) / config.NOTES_FILE).write_text(json.dumps(notes, indent=2))
    except OSError as exc:
        raise DataError("The trainer notes could not be saved.",
                        "Check you are allowed to write to the data folder.") from exc


# what examiners said, from the video transcripts (only some subjects have one)
EVENT_LABELS = {"exam_start": "Exam starts", "side_switch": "Switches side", "lump_reported": "Lump reported",
                "axilla_check": "Checks armpit", "exam_end": "Exam ends", "examiner_summary": "Examiner summary",
                "instruction": "Researcher instruction", "interruption": "Interruption", "comment": "Comment"}
SIDE_WORDS = {"L": "left breast", "R": "right breast"}


def load_events(folder: Path) -> dict[str, list[dict]]:
    """Transcript events per subject. Times are seconds in the recording file. Empty if there is no file."""
    table = _read_table(Path(folder) / config.EVENTS_FILE)
    if table is None or not {"subject", "sensor_time_s", "event"} <= set(table.columns):
        return {}
    out: dict[str, list[dict]] = {}
    for _, row in table.iterrows():
        t = pd.to_numeric(row["sensor_time_s"], errors="coerce")
        if pd.isna(t):
            continue
        where = ", ".join(w for w in (SIDE_WORDS.get(row.get("side", ""), ""), row.get("location", "")) if w)
        out.setdefault(row["subject"], []).append({
            "time": float(t), "kind": row["event"], "label": EVENT_LABELS.get(row["event"], row["event"]),
            "where": where, "note": row.get("note", "")})
    return out


# session videos (confidential, never in git): data/videos.csv maps a subject to a file in the videos folder
def video_path(directory: Path, name: str) -> Path | None:
    """Only direct, non-empty media files may be referenced by a portable videos.csv."""
    if not name or name.startswith(".") or any(c in name for c in "/\\:\0"):
        return None
    path = directory / name
    try:
        if (path.suffix.lower() in config.VIDEO_TYPES and not path.is_symlink()
                and path.is_file() and path.stat().st_size):
            return path
    except OSError:
        pass  # a disconnected drive should not prevent review of the sensor data
    return None


def load_videos(folder: Path) -> dict[str, dict]:
    """subject -> {"file": name in the videos folder, "offset": seconds added to recording time}."""
    table = _read_table(Path(folder) / config.VIDEOS_FILE)
    if table is None or not {"subject", "video_file"} <= set(table.columns):
        return {}
    out = {}
    for _, row in table.iterrows():
        offset = pd.to_numeric(row.get("video_offset_s", ""), errors="coerce")
        out[row["subject"]] = {"file": row["video_file"], "offset": float(offset) if np.isfinite(offset) else 0.0}
    return out


def save_video(folder: Path, subject: str, file: str, offset: float) -> None:
    """Write one examination's clip and offset into videos.csv (chosen or lined up in the app), keeping
    every other column of the lab's table as it is. A clip chosen here is marked so in `matched_as`."""
    path = Path(folder) / config.VIDEOS_FILE
    columns = ["subject", "video_file", "video_offset_s"]
    try:
        table = pd.read_csv(path, dtype=str).fillna("") if path.is_file() else pd.DataFrame(columns=columns)
    except Exception:
        table = pd.DataFrame(columns=columns)
    table.columns = [c.strip() for c in table.columns]
    for col in columns:
        if col not in table.columns:
            table[col] = ""
    if not (table["subject"] == subject).any():
        table = pd.concat([table, pd.DataFrame([{"subject": subject}])], ignore_index=True).fillna("")
    row = table["subject"] == subject
    if "matched_as" in table.columns and (table.loc[row, "video_file"] != file).any():
        table.loc[row, "matched_as"] = "chosen in the app"
    table.loc[row, "video_file"] = file
    table.loc[row, "video_offset_s"] = f"{round(float(offset), 2):g}"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(path, index=False)
    except OSError as exc:
        raise DataError(f"{config.VIDEOS_FILE} could not be saved.",
                        "Check you are allowed to write to the data folder.") from exc
