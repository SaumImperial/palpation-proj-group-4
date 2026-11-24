"""Summary of one examination: every metric beside the senior average, tips, PDF export."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from .. import analysis, io, metrics, report
from ..errors import PalpationError
from . import colours, dialogs
from .session import Session
from .widgets.map_view import MapView
from .widgets.metric_table import MetricTable


class SummaryView(QWidget):
    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.exam_box = QComboBox()
        self.exam_box.setMinimumWidth(260)
        self.export = QPushButton("Export PDF report…")
        self.table = MetricTable()
        self.map = MapView("Coverage: green = examined, blue = missed")
        self.tips = QLabel()
        self.tips.setWordWrap(True)
        self.tips.setTextFormat(Qt.RichText)
        self.tips.setAlignment(Qt.AlignTop)

        top = QHBoxLayout()
        top.addWidget(QLabel("Examination:"))
        top.addWidget(self.exam_box)
        top.addWidget(self.export)
        top.addStretch(1)
        tips_box = QGroupBox("Feedback")
        QVBoxLayout(tips_box).addWidget(self.tips)
        right = QVBoxLayout()
        right.addWidget(self.map, 3)
        right.addWidget(tips_box, 2)
        body = QHBoxLayout()
        body.addWidget(self.table, 5)
        body.addLayout(right, 4)
        box = QVBoxLayout(self)
        box.addLayout(top)
        box.addLayout(body, 1)

        self.exam_box.currentIndexChanged.connect(self.refresh)
        self.export.clicked.connect(self.choose_and_export)
        session.dataset_changed.connect(self._dataset_changed)

    @property
    def exam_id(self) -> str | None:
        return self.exam_box.currentData()

    def show_exam(self, exam_id: str) -> None:
        self.exam_box.setCurrentIndex(max(self.exam_box.findData(exam_id), 0))

    def _dataset_changed(self) -> None:
        keep = self.exam_id
        d = self.session.dataset
        self.map.set_scene(d.geometry, d.surface, self.session.grid)
        self.exam_box.blockSignals(True)
        self.exam_box.clear()
        for exam in d.exams:
            self.exam_box.addItem(exam.title, exam.exam_id)
        self.exam_box.setCurrentIndex(max(self.exam_box.findData(keep), 0))
        self.exam_box.blockSignals(False)
        self._stale = True
        if self.isVisible():
            self.refresh()

    def showEvent(self, event) -> None:
        # the senior average needs every examination processed, so wait until the tab is opened
        if getattr(self, "_stale", False):
            self.refresh()
        super().showEvent(event)

    def refresh(self) -> None:
        if not self.exam_id:
            return
        self._stale = False
        d = self.session.data(self.exam_id)
        geometry, grid = self.session.dataset.geometry, self.session.grid
        self.table.fill(metrics.metric_catalogue(geometry),
                        {"This examination": d.metrics, "Senior average": self.session.senior_average()},
                        difference=("Senior average", "This examination"), difference_title="Difference")
        self.map.set_heat(colours.coverage_rgba(d.dwell, grid.any_breast, show_missed=True))
        tips = metrics.feedback(d.metrics, geometry)
        self.tips.setText("<ul style='margin-left:-18px'>" + "".join(f"<li style='margin-bottom:8px'>{t}</li>" for t in tips) + "</ul>")

    def export_to(self, path: Path | str) -> Path:
        d = self.session.data(self.exam_id)
        geometry = self.session.dataset.geometry
        return report.write_report(path, d.exam, d.proc, d.metrics, geometry, self.session.grid, d.dwell,
                                   metrics.feedback(d.metrics, geometry), self.session.senior_average(),
                                   self.session.notes.get(self.exam_id, ""), cohort=self.session.table(),
                                   events=analysis.exam_events(io.load_events(self.session.dataset.folder)
                                                               .get(self.exam_id, []), d.proc.samples))

    def choose_and_export(self) -> None:
        if not self.exam_id:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save report", f"{self.exam_id}_report.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            saved = self.export_to(path)
        except PalpationError as err:
            dialogs.show_error(err, self)
            return
        dialogs.show_info("Report saved.", str(saved), self)
