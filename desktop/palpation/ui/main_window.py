"""Main window: toolbar for opening data, and one tab per view."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QComboBox, QFileDialog, QLabel, QMainWindow, QTabWidget, QToolBar

from .. import config, io
from ..errors import PalpationError
from . import dialogs
from .model3d_view import Model3DView
from .table_view import TableView
from .compare_view import CompareView
from .review_view import ReviewView
from .session import Session
from .summary_view import SummaryView


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(config.APP_NAME)
        self.resize(1400, 860)
        self.session = Session()

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.review = ReviewView(self.session)
        self.compare = CompareView(self.session)
        self.tabs.addTab(self.review, "Review")
        self.summary = SummaryView(self.session)
        self.tabs.addTab(self.compare, "Compare two")
        self.table = TableView(self.session)
        self.model3d = Model3DView(self.session)
        self.tabs.addTab(self.summary, "Summary and report")
        self.tabs.addTab(self.table, "All examinations")
        self.tabs.addTab(self.model3d, "3D view")
        self.table.compare_requested.connect(self.open_comparison)
        self.table.review_requested.connect(self.open_review)

        bar = QToolBar("Data")
        bar.setMovable(False)
        self.addToolBar(bar)
        bar.addAction("Open study data", lambda: self.open_path(io.default_data_folder()))
        bar.addAction("Open folder…", self.choose_folder)
        bar.addAction("Open single file…", self.choose_file)
        bar.addSeparator()
        bar.addWidget(QLabel(" Version: "))
        self.version = QComboBox()
        for key in config.VERSIONS:
            self.version.addItem(io.version_label(key), key)
        self.version.setToolTip("Raw data: as recorded, cleaned by this app.\n"
                                "High force filtered: the customer's copy with force spikes removed.\n"
                                "Moving average: the customer's copy with position and force smoothed.")
        self.version.currentIndexChanged.connect(self._version_chosen)
        bar.addWidget(self.version)
        bar.addSeparator()
        self.trim = QCheckBox("Trim waiting time at start and end")
        self.trim.setToolTip("Cut the time before the first touch and after the last touch from every examination")
        self.trim.toggled.connect(self._guard(self.session.set_trim))
        bar.addWidget(self.trim)
        self.status = QLabel("No data loaded. Click 'Open study data'.")
        self.statusBar().addWidget(self.status)

    def open_comparison(self, exam_a: str, exam_b: str) -> None:
        self.compare.open_pair(exam_a, exam_b)
        self.tabs.setCurrentWidget(self.compare)

    def open_review(self, exam_id: str) -> None:
        self.review.show_exam(exam_id)
        self.tabs.setCurrentWidget(self.review)

    def _show_version(self) -> None:
        """Select the loaded version and grey out versions that are not on this computer."""
        found = io.available_versions(self.session.path) if self.session.path else list(config.VERSIONS)
        for i in range(self.version.count()):
            self.version.model().item(i).setEnabled(self.version.itemData(i) in found)
        self.version.blockSignals(True)
        self.version.setCurrentIndex(max(self.version.findData(self.session.version), 0))
        self.version.blockSignals(False)

    def _guard(self, fn):
        """Wrap a handler so our own errors become a message box."""
        def run(*args):
            try:
                fn(*args)
            except PalpationError as err:
                dialogs.show_error(err, self)
        return run

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose the folder that holds the recordings")
        if folder:
            self.open_path(folder)

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose one recording", "", "Recordings (*.csv)")
        if path:
            self.open_path(path)

    def _version_chosen(self) -> None:
        version = self.version.currentData()
        if self.session.dataset is not None and version != self.session.version and Path(self.session.path).is_dir():
            self.open_path(self.session.path, version)
        else:
            self.session.version = version

    def open_path(self, path: Path | str, version: str | None = None) -> bool:
        try:
            self.session.open(path, version)
        except PalpationError as err:
            dialogs.show_error(err, self)
            self._show_version()
            return False
        self._show_version()
        d = self.session.dataset
        pads = sum(e.pad_path is not None for e in d.exams)
        self.status.setText(f"{len(d.exams)} examination(s) loaded ({io.version_label(self.session.version).lower()}, "
                            f"{pads} with pressure-pad data) from {d.folder}")
        if d.problems:
            dialogs.show_info(f"{len(d.problems)} file(s) could not be used and were skipped.",
                              "\n\n".join(d.problems[:5]), self)
        return True
