"""What is currently loaded, shared by every view. Results are cached per examination."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6.QtCore import QObject, Signal

from .. import config, io, metrics, processing
from ..errors import DataError
from ..model import Dataset, Examination


@dataclass
class ExamData:
    """One examination with everything the views need already worked out."""
    exam: Examination
    proc: processing.Processed
    metrics: dict[str, float]
    dwell: np.ndarray           # seconds of contact per coverage cell, whole exam
    first_touch: np.ndarray     # time each cell was first touched


class Session(QObject):
    dataset_changed = Signal()

    def __init__(self):
        super().__init__()
        self.dataset: Dataset | None = None
        self.grid: metrics.CoverageGrid | None = None
        self.trim = False
        self.version = config.DEFAULT_VERSION
        self.path: Path | None = None
        self.notes: dict[str, str] = {}
        self._cache: dict[str, ExamData] = {}
        self._table: pd.DataFrame | None = None
        self._pads: dict[str, processing.PadProcessed | None] = {}
        self.pad_problems: dict[str, str] = {}

    def open(self, path: Path | str, version: str | None = None) -> None:
        """Load one version of a study folder, or a single CSV file."""
        path = Path(path)
        version = version or self.version
        dataset = io.load_single(path) if path.is_file() else io.load_dataset(path, version)
        self.path, self.version = path, dataset.exams[0].version or version
        self.dataset = dataset
        self.grid = metrics.CoverageGrid(dataset.geometry)
        self.notes = io.load_notes(dataset.folder)
        self._reset()

    def set_trim(self, trim: bool) -> None:
        if trim != self.trim:
            self.trim = trim
            self._reset()

    def _reset(self) -> None:
        self._cache.clear()
        self._pads.clear()
        self.pad_problems.clear()
        self._table = None
        self.dataset_changed.emit()

    @property
    def exam_ids(self) -> list[str]:
        return [e.exam_id for e in self.dataset.exams] if self.dataset else []

    def data(self, exam_id: str) -> ExamData:
        if exam_id not in self._cache:
            exam = self.dataset.exam(exam_id)
            proc = processing.process(exam, self.dataset.geometry, self.trim)
            self._cache[exam_id] = ExamData(
                exam, proc, metrics.compute_metrics(proc, self.dataset.geometry, self.grid),
                self.grid.dwell(proc.samples), self.grid.first_touch(proc.samples))
        return self._cache[exam_id]

    def pad(self, exam_id: str) -> processing.PadProcessed | None:
        """Processed pressure-pad frames, or None when there is no usable pad file."""
        if exam_id not in self._pads:
            exam, result = self.dataset.exam(exam_id), None
            if exam.pad_path is not None:
                try:
                    raw = io.load_pad(exam.pad_path, self.dataset.geometry.pad)
                    result = processing.process_pad(raw, self.data(exam_id).proc.samples)
                except DataError as err:
                    self.pad_problems[exam_id] = str(err)
            while len(self._pads) >= config.PAD_CACHE_SIZE:      # the frames are large, keep only a few
                self._pads.pop(next(iter(self._pads)))
            self._pads[exam_id] = result
        return self._pads[exam_id]

    def table(self) -> pd.DataFrame:
        """Every metric for every examination, one row each."""
        if self._table is None:
            self._table = pd.DataFrame(
                [metrics.table_row(d.exam, d.metrics) for d in map(self.data, self.exam_ids)])
        return self._table

    def senior_average(self) -> dict[str, float] | None:
        return metrics.reference_average(self.table(), "senior")

    def set_note(self, exam_id: str, text: str) -> None:
        if text.strip():
            self.notes[exam_id] = text
        else:
            self.notes.pop(exam_id, None)
        io.save_notes(self.dataset.folder, self.notes)
