"""What is currently loaded on the server, with results cached per examination."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, ml, model_fit, processing
from .analysis import metrics, patterns, styles, under
from .data import io
from .errors import DataError


@dataclass
class ExamData:
    exam: object
    proc: processing.Processed
    metrics: dict[str, float]
    dwell: np.ndarray
    first_touch: np.ndarray
    under: np.ndarray | None = None       # [rows, 2 fingers]: touching under a breast (estimate; needs the 3D model)


log = logging.getLogger("palpation")


class Store:
    def __init__(self):
        self.dataset = None
        self.version = config.DEFAULT_VERSION
        self.path: Path | None = None
        self.grid = None
        self.notes: dict[str, str] = {}
        self.events: dict[str, list[dict]] = {}
        self.videos: dict[str, dict] = {}
        self._cache: dict[tuple[str, bool], ExamData] = {}
        self._tables: dict[bool, pd.DataFrame] = {}
        self._pads: dict[tuple[str, bool], processing.PadProcessed] = {}
        self._offsets: dict[str, dict] = {}
        self._patterns: dict[tuple[str, bool], dict] = {}
        self._similarity: dict[bool, dict] = {}

    def open(self, path: Path | str, version: str | None = None) -> None:
        """Load one version of the study folder, or a single CSV."""
        path = Path(path)
        version = version or self.version
        if version not in config.VERSIONS:
            raise DataError(f"'{version}' is not one of the data versions.",
                            "Choose raw data, high force filtered or moving average.")
        dataset = io.load_single(path) if path.is_file() else io.load_dataset(path, version)
        for note in dataset.notes:
            log.info(note)
        self.path, self.version = path, dataset.exams[0].version or version
        self.dataset = dataset
        self.grid = metrics.CoverageGrid(dataset.geometry)
        self.notes = io.load_notes(dataset.folder)
        self.events = io.load_events(dataset.folder)
        self.videos = io.load_videos(dataset.folder)
        self._cache.clear()
        self._tables.clear()
        self._offsets.clear()
        self._pads.clear()
        self._patterns.clear()
        self._similarity.clear()

    def require(self):
        if self.dataset is None:
            raise DataError("No data is loaded yet.", "Choose the data folder in the toolbar.")
        return self.dataset

    def data(self, exam_id: str, trim: bool = False) -> ExamData:
        dataset = self.require()
        key = (exam_id, trim)
        if key not in self._cache:
            try:
                exam = dataset.exam(exam_id)
            except KeyError:
                raise DataError(f"There is no examination called '{exam_id}'.",
                                "It may belong to a folder that is no longer loaded. Reload the page.") from None
            proc = processing.process(exam, dataset.geometry, trim)
            m = metrics.compute_metrics(proc, dataset.geometry, self.grid)
            below = None
            if under.model() is not None:
                untrimmed = self.data(exam_id, False).proc if trim else proc
                below = under.under_mask(proc.samples, self._offset(exam_id, untrimmed)["offset"])
            m.update({f"under_{k}_s": v for k, v in under.time_under(proc.samples, below, dataset.geometry.breasts).items()})
            self._cache[key] = ExamData(exam, proc, m, self.grid.dwell(proc.samples),
                                        self.grid.first_touch(proc.samples), below)
        return self._cache[key]

    def _offset(self, exam_id: str, untrimmed: processing.Processed) -> dict:
        if exam_id not in self._offsets:
            self._offsets[exam_id] = model_fit.fit_offset(untrimmed.samples)
        return self._offsets[exam_id]

    def model_offset(self, exam_id: str) -> dict:
        """Shift of the 3D model for this recording (see model_fit.py), worked out once per loaded dataset."""
        return self._offset(exam_id, self.data(exam_id, False).proc)

    def patterns(self, exam_id: str, trim: bool = False) -> dict:
        """Search-pattern analysis (analysis/patterns.py), worked out once per examination."""
        key = (exam_id, trim)
        if key not in self._patterns:
            d = self.data(exam_id, trim)
            self._patterns[key] = patterns.analyse(d.proc, self.require().geometry, d.under)
        return self._patterns[key]

    def similarity(self, trim: bool = False) -> dict:
        """Motion motifs and similarity over every examination (ml.py), worked out once per dataset."""
        if trim not in self._similarity:
            exams = [{"id": e.exam_id, "proc": self.data(e.exam_id, trim).proc,
                      "regionString": self.patterns(e.exam_id, trim)["regionString"]} for e in self.require().exams]
            self._similarity[trim] = ml.analyse(exams, self.dataset.geometry)
        return self._similarity[trim]

    def pad(self, exam_id: str, trim: bool = False) -> processing.PadProcessed:
        """Processed pressure-pad frames. Only a few are kept because they are large."""
        key = (exam_id, trim)
        if key not in self._pads:
            d = self.data(exam_id, trim)
            if d.exam.pad_path is None:
                raise DataError(f"'{exam_id}' has no pressure-pad data in this version.",
                                "Try the moving-average version, which has pad data for every subject.")
            raw = io.load_pad(d.exam.pad_path, self.dataset.geometry.pad)
            while len(self._pads) >= config.PAD_CACHE_SIZE:
                self._pads.pop(next(iter(self._pads)))
            self._pads[key] = processing.process_pad(raw, d.proc.samples)
        return self._pads[key]

    def table(self, trim: bool = False) -> pd.DataFrame:
        if trim not in self._tables:
            rows = [metrics.table_row(d.exam, d.metrics)
                    for d in (self.data(e.exam_id, trim) for e in self.require().exams)]
            self._tables[trim] = pd.DataFrame(rows)
        return self._tables[trim]

    def transcript(self, exam_id: str, trim: bool = False) -> list[dict]:
        """What the examiner said, on the examination's own clock."""
        d = self.data(exam_id, trim)
        return styles.exam_events(self.events.get(d.exam.exam_id, []), d.proc.samples)

    def senior_average(self, trim: bool = False) -> dict[str, float] | None:
        return metrics.reference_average(self.table(trim), "senior")

    def set_note(self, exam_id: str, text: str) -> None:
        if text.strip():
            self.notes[exam_id] = text
        else:
            self.notes.pop(exam_id, None)
        io.save_notes(self.require().folder, self.notes)
