"""What is currently loaded on the server, with results cached per examination."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, model_fit, processing
from .analysis import metrics, pathing, styles
from .data import io
from .errors import DataError
from .ml import route_model, skill, strokes, transcript_check


@dataclass
class ExamData:
    exam: object
    proc: processing.Processed
    metrics: dict[str, float]
    dwell: np.ndarray
    first_touch: np.ndarray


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
        self._routes: dict[bool, dict] = {}
        self._ml: dict[tuple, dict] = {}
        self.route_model = route_model.load(config.MODEL_DIR)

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
        self._routes.clear()
        self._ml.clear()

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
            self._cache[key] = ExamData(exam, proc, metrics.compute_metrics(proc, dataset.geometry, self.grid),
                                        self.grid.dwell(proc.samples), self.grid.first_touch(proc.samples))
        return self._cache[key]

    def model_offset(self, exam_id: str) -> dict:
        """Shift of the 3D model for this recording (see model_fit.py), worked out once per loaded dataset."""
        if exam_id not in self._offsets:
            self._offsets[exam_id] = model_fit.fit_offset(self.data(exam_id, False).proc.samples)
        return self._offsets[exam_id]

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

    def procs(self, trim: bool = False) -> dict[str, processing.Processed]:
        return {e.exam_id: self.data(e.exam_id, trim).proc for e in self.require().exams}

    def ideal(self) -> pathing.Route:
        """The ideal vertical-strip route over the loaded geometry."""
        self.require()
        return self.grid.ideal

    def learned_route(self, trim: bool = False) -> dict:
        """Zone-to-zone route learnt from the most efficient examiners with good coverage."""
        if trim not in self._routes:
            geometry = self.require().geometry
            teachers = pathing.best_examiners(self.table(trim))
            seqs = [pathing.zone_sequence(self.data(i, trim).proc, geometry) for i in teachers]
            self._routes[trim] = {**pathing.learn_route(seqs, geometry), "from": teachers}
        return self._routes[trim]

    def train_route_model(self) -> route_model.RouteModel:
        """Train the route model on every loaded recording and save it in data/model (not in git)."""
        dataset = self.require()
        try:
            model = route_model.train(self.procs(), dataset.geometry, self.table())
        except ValueError as err:
            raise DataError("The route model could not be trained.", str(err)) from err
        model.save(config.MODEL_DIR)
        self.route_model = model
        return model

    def trained_model(self) -> route_model.RouteModel:
        return self.route_model or self.train_route_model()

    def _once(self, name: str, trim: bool, work):
        key = (name, trim)
        if key not in self._ml:
            self._ml[key] = work()
        return self._ml[key]

    def stroke_types(self, trim: bool = False) -> dict:
        return self._once("strokes", trim, lambda: strokes.stroke_types(self.procs(trim), self.require().geometry))

    def skill_check(self, trim: bool = False) -> dict:
        def work():
            frame, names = skill.feature_frame(self.table(trim), self.stroke_types(trim))
            return skill.evaluate(frame, names)
        return self._once("skill", trim, work)

    def transcript_check(self) -> dict:
        return self._once("transcripts", False, lambda: transcript_check.transcript_check(self.procs(), self.events))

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
