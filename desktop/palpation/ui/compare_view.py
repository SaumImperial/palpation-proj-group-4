"""Two examinations side by side with linked playback and a table of differences."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget

from ..metrics import metric_catalogue
from .session import Session
from .widgets.exam_pane import COVERAGE, RECENT, ExamPane
from .widgets.metric_table import MetricTable
from .widgets.playback import PlaybackBar, PlaybackClock, clock_text


class CompareView(QWidget):
    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.clock = PlaybackClock()
        self.bar = PlaybackBar(self.clock)
        self.panes = [ExamPane(session, single_map=True), ExamPane(session, single_map=True)]
        self.boxes = [QComboBox(), QComboBox()]
        self.table = MetricTable()

        self.align = QComboBox()
        self.align.addItem("Line up by seconds", "seconds")
        self.align.addItem("Line up by % of examination", "percent")
        self.align.setToolTip("By %: both examinations start and finish together, however long each took")
        self.mode = QComboBox()
        self.mode.addItem("Map shows: last X seconds", RECENT)
        self.mode.addItem("Map shows: coverage so far", COVERAGE)
        self.lumps = QCheckBox("Show lumps")

        top = QHBoxLayout()
        for w in (self.align, self.mode, self.lumps):
            top.addWidget(w)
        top.addStretch(1)

        columns = QSplitter(Qt.Horizontal)
        for name, box, pane in zip("AB", self.boxes, self.panes):
            side = QWidget()
            lay = QVBoxLayout(side)
            lay.setContentsMargins(0, 0, 0, 0)
            head = QHBoxLayout()
            head.addWidget(QLabel(f"<b>Examination {name}:</b>"))
            head.addWidget(box, 1)
            lay.addLayout(head)
            lay.addWidget(pane, 1)
            columns.addWidget(side)
            box.currentIndexChanged.connect(self._exams_chosen)
            pane.seek.connect(lambda t, p=pane: self._seek_from(p, t))
        columns.addWidget(self.table)
        columns.setSizes([440, 440, 500])

        box = QVBoxLayout(self)
        box.addLayout(top)
        box.addWidget(columns, 1)
        box.addWidget(self.bar)

        self.align.currentIndexChanged.connect(self._exams_chosen)
        self.mode.currentIndexChanged.connect(lambda: [p.set_map_mode(self.mode.currentData()) for p in self.panes])
        self.lumps.toggled.connect(lambda on: [p.set_lumps_visible(on) for p in self.panes])
        self.clock.position_changed.connect(self._tick)
        self.bar.trail_changed.connect(lambda _: self._tick(self.clock.position))
        QShortcut(QKeySequence(Qt.Key_Space), self, self.clock.toggle)
        session.dataset_changed.connect(self._dataset_changed)

    def open_pair(self, exam_a: str, exam_b: str) -> None:
        for box, exam_id in zip(self.boxes, (exam_a, exam_b)):
            box.blockSignals(True)
            box.setCurrentIndex(max(box.findData(exam_id), 0))
            box.blockSignals(False)
        self._exams_chosen()

    def _dataset_changed(self) -> None:
        self.clock.pause()
        exams = self.session.dataset.exams
        self.lumps.setEnabled(bool(self.session.dataset.geometry.lumps))
        for pane, box in zip(self.panes, self.boxes):
            pane.set_scene()
            pane.set_lumps_visible(self.lumps.isChecked())
            box.blockSignals(True)
            box.clear()
            for exam in exams:
                box.addItem(exam.title, exam.exam_id)
            box.blockSignals(False)
        # a helpful starting pair: the first senior against the first junior
        senior = next((e.exam_id for e in exams if e.level == "senior"), exams[0].exam_id)
        junior = next((e.exam_id for e in exams if e.level == "junior"), exams[-1].exam_id)
        self.open_pair(senior, junior)

    def _durations(self) -> list[float]:
        return [p.data.proc.duration if p.data else 0.0 for p in self.panes]

    def _exams_chosen(self) -> None:
        for pane, box in zip(self.panes, self.boxes):
            pane.set_exam(box.currentData())
        longest = max(self._durations() + [1.0])
        if self.align.currentData() == "percent":
            self.clock.set_span(100.0, rate=100.0 / longest)
            self.bar.formatter = lambda pos, span: f"{pos:.0f}% of examination"
        else:
            self.clock.set_span(longest)
            self.bar.formatter = lambda pos, span: f"{clock_text(pos)} / {clock_text(span)}"
        self.clock.seek(0.0)
        a, b = (p.data for p in self.panes)
        if a and b:
            self.table.fill(metric_catalogue(self.session.dataset.geometry),
                            {"A": a.metrics, "B": b.metrics}, difference=("A", "B"), difference_title="B − A")

    def _pane_time(self, position: float, duration: float) -> float:
        if self.align.currentData() == "percent":
            return position / 100.0 * duration
        return min(position, duration)

    def _tick(self, position: float) -> None:
        for pane, duration in zip(self.panes, self._durations()):
            pane.set_time(self._pane_time(position, duration), self.bar.trail_seconds)

    def _seek_from(self, pane: ExamPane, t: float) -> None:
        """A click on one pressure plot moves both examinations."""
        duration = pane.data.proc.duration if pane.data else 0.0
        if self.align.currentData() == "percent" and duration:
            self.clock.seek(100.0 * t / duration)
        else:
            self.clock.seek(t)
