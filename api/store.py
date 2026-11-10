"""Keeps the loaded data in memory so files are only read once."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from . import config, loader, processing
from .errors import NotFoundError
from .model import Dataset, Examination
from .processing import Processed


def data_folder() -> Path:
    """The PALPATION_DATA environment variable overrides the default folder."""
    return Path(os.environ.get("PALPATION_DATA", config.DATA_DIR))


@lru_cache(maxsize=1)
def dataset() -> Dataset:
    return loader.load_dataset(data_folder())


def exam(exam_id: str) -> Examination:
    try:
        return dataset().exam(exam_id)
    except KeyError:
        raise NotFoundError(f"There is no examination called '{exam_id}'.",
                            "Pick one from the list.") from None


@lru_cache(maxsize=64)
def processed(exam_id: str, trim: bool) -> Processed:
    return processing.process(exam(exam_id), dataset().geometry, trim)


def reset() -> None:
    """Forget everything, for example after the data folder changes."""
    dataset.cache_clear()
    processed.cache_clear()
