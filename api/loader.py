"""Reading data files. This is the only module that knows the raw column names."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config
from .errors import DataError

# Our name -> column name in the recording CSV. Edit this when the real files arrive.
COLUMN_MAP = {
    "t": "Time",
    "x1": "X1", "y1": "Y1", "z1": "Z1", "f1": "Force1",     # left index finger
    "x2": "X2", "y2": "Y2", "z2": "Z2", "f2": "Force2",     # right index finger
}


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
