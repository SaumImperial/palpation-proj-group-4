"""What is currently loaded on the server, with results cached per examination."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, model_fit, processing
from .analysis import metrics, pathing, patterns, styles, under
from .data import io
from .errors import DataError
from .ml import route_model, skill, transcript_check
from .ml import similarity as similarity_ml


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
        self._routes: dict[bool, dict] = {}
        self._ml: dict[tuple, dict] = {}
        self.route_model = route_model.load(config.MODEL_DIR)
        self.on_open = None     # called with the folder after each successful open (the desktop app remembers it)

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
        self._routes.clear()
        self._ml.clear()
        if self.on_open:
            self.on_open(path)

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
        """Motion motifs and similarity over every examination (ml/similarity.py), worked out once per dataset."""
        if trim not in self._similarity:
            exams = [{"id": e.exam_id, "proc": self.data(e.exam_id, trim).proc,
                      "regionString": self.patterns(e.exam_id, trim)["regionString"]} for e in self.require().exams]
            self._similarity[trim] = similarity_ml.analyse(exams, self.dataset.geometry)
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

    def skill_check(self, trim: bool = False) -> dict:
        def work():
            frame, names = skill.feature_frame(self.table(trim), self.similarity(trim)["motifs"])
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

    @property
    def videos_dir(self) -> Path:
        """Resolve clips against the open dataset, even before the desktop callback runs."""
        return Path(os.environ.get("PALPATION_VIDEOS_DIR", self.require().folder / "videos"))

    def set_video(self, exam_id: str, file: str | None, offset: float) -> None:
        """Keep an examination's clip (a file in the videos folder; None = the current one) and offset."""
        dataset = self.require()
        if not any(e.exam_id == exam_id for e in dataset.exams):
            raise DataError(f"'{exam_id}' is not one of the loaded examinations.", "Reload the page.")
        current = self.videos.get(exam_id)
        file = file or (current["file"] if current else "")
        if not file:
            raise DataError("No clip is chosen for this examination.", "Choose one of the files in the videos folder.")
        if io.video_path(self.videos_dir, file) is None:
            raise DataError(f"'{file}' is not a usable clip.", f"Check the files in {self.videos_dir}.")
        io.save_video(dataset.folder, exam_id, file, float(offset))
        self.videos[exam_id] = {"file": file, "offset": float(offset)}

    def list_videos(self) -> list[dict]:
        """Every clip in the videos folder, with the examinations that use it."""
        directory = self.videos_dir
        if not directory.is_dir():
            return []
        used: dict[str, list[str]] = {}
        for eid, v in self.videos.items():
            used.setdefault(v["file"], []).append(eid)
        return [{"file": p.name, "sizeMb": round(p.stat().st_size / 1e6, 1), "usedBy": sorted(used.get(p.name, []))}
                for p in sorted(directory.iterdir()) if io.video_path(directory, p.name)]

    def set_note(self, exam_id: str, text: str) -> None:
        if text.strip():
            self.notes[exam_id] = text
        else:
            self.notes.pop(exam_id, None)
        io.save_notes(self.require().folder, self.notes)
