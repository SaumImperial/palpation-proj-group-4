"""All examinations: every metric in a sortable table, group averages, and pick-two-to-compare."""

from __future__ import annotations

import math

import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QItemSelectionModel, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QLabel, QPushButton,
                               QSplitter, QTableView, QVBoxLayout, QWidget)

from .. import metrics
from ..errors import DataError
from . import dialogs
from .session import Session

INFO_HEADINGS = {"exam_id": "Examination", "participant_id": "Participant", "level": "Experience", "mode": "Mode",
                 "group": "Group", "count": "Examinations"}
SORT_ROLE = Qt.UserRole


class FrameModel(QAbstractTableModel):
    """Shows a pandas table. Numbers are formatted for reading but sorted as numbers."""

    def __init__(self, frame: pd.DataFrame, catalogue: list[metrics.MetricInfo]):
        super().__init__()
        self.frame = frame
        self.info = {i.key: i for i in catalogue}

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.frame)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.frame.columns)

    def data(self, index, role=Qt.DisplayRole):
        key = self.frame.columns[index.column()]
        value = self.frame.iat[index.row(), index.column()]
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        if role == Qt.DisplayRole:
            if not number:
                return str(value)
            if math.isnan(value):
                return "never" if key.endswith("_first_s") else "–"
            return f"{value:.{self.info[key].decimals if key in self.info else 0}f}"
        if role == SORT_ROLE:
            return (math.inf if math.isnan(value) else float(value)) if number else str(value)
        if role == Qt.TextAlignmentRole and number:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation != Qt.Horizontal:
            return None
        key = self.frame.columns[section]
        info = self.info.get(key)
        if role == Qt.DisplayRole:
            if not info:
                return INFO_HEADINGS.get(key, key)
            return f"{info.label} ({info.unit})" if info.unit else info.label
        if role == Qt.ToolTipRole and info:
            return f"{info.group}: {info.label}"
        return None


def group_average_frame(table: pd.DataFrame) -> pd.DataFrame:
    """Junior vs senior, then patient vs teaching mode, one row each."""
    parts = []
    for column, title in (("level", "Experience"), ("mode", "Mode")):
        means = metrics.group_means(table, column)
        means.insert(0, "count", table.groupby(column).size())
        means.insert(0, "group", [f"{title}: {name}" for name in means.index])
        parts.append(means.reset_index(drop=True))
    return pd.concat(parts, ignore_index=True)


class TableView(QWidget):
    compare_requested = Signal(str, str)
    review_requested = Signal(str)

    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.group_box = QComboBox()
        self.compare = QPushButton("Compare the two selected")
        self.compare.setEnabled(False)
        self.open = QPushButton("Open in review")
        self.open.setEnabled(False)
        self.save = QPushButton("Save table as CSV…")
        self.hint = QLabel("Click a column heading to sort. Hold Cmd (Mac) or Ctrl (Windows) to select two rows.")

        self.exams = QTableView()
        self.exams.setSortingEnabled(True)
        self.exams.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.exams.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.exams.setAlternatingRowColors(True)
        self.exams.verticalHeader().hide()
        self.averages = QTableView()
        self.averages.setSelectionMode(QAbstractItemView.NoSelection)
        self.averages.verticalHeader().hide()
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSortRole(SORT_ROLE)
        self.exams.setModel(self.proxy)

        top = QHBoxLayout()
        for w in (QLabel("Show:"), self.group_box, self.compare, self.open, self.save, self.hint):
            top.addWidget(w)
        top.addStretch(1)
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.exams)
        lower = QWidget()
        lay = QVBoxLayout(lower)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel("<b>Group averages</b>"))
        lay.addWidget(self.averages)
        split.addWidget(lower)
        split.setSizes([520, 190])
        box = QVBoxLayout(self)
        box.addLayout(top)
        box.addWidget(split, 1)

        self.group_box.currentIndexChanged.connect(self._fill)
        self.compare.clicked.connect(self._compare)
        self.open.clicked.connect(lambda: self.review_requested.emit(self.selected()[0]))
        self.exams.doubleClicked.connect(lambda index: self.review_requested.emit(self._exam_at(index)))
        self.save.clicked.connect(self._save)
        session.dataset_changed.connect(self._dataset_changed)

    def _dataset_changed(self) -> None:
        self._stale = True
        if self.isVisible():
            self.refresh()

    def showEvent(self, event) -> None:
        if getattr(self, "_stale", False):
            self.refresh()
        super().showEvent(event)

    def refresh(self) -> None:
        self._stale = False
        self.catalogue = metrics.metric_catalogue(self.session.dataset.geometry)
        self.group_box.blockSignals(True)
        self.group_box.clear()
        self.group_box.addItem("Main measures", "main")
        for group in dict.fromkeys(i.group for i in self.catalogue):
            self.group_box.addItem(group, group)
        self.group_box.addItem("Everything", "all")
        self.group_box.blockSignals(False)
        self._fill()

    def _columns(self) -> list[str]:
        choice = self.group_box.currentData()
        if choice == "main":
            breasts = [f"coverage_{k}_pct" for k in self.session.dataset.geometry.breasts]
            firsts = [f"lump{l.lump_id}_first_s" for l in self.session.dataset.geometry.lumps]
            return ["exam_time_s", "coverage_total_pct", *breasts, "mean_force", "peak_force",
                    "light_pct", "medium_pct", "deep_pct", "n_presses", *firsts]
        return [i.key for i in self.catalogue if choice == "all" or i.group == choice]

    def _fill(self) -> None:
        table, columns = self.session.table(), self._columns()
        self.model = FrameModel(table[metrics.INFO_COLUMNS + columns], self.catalogue)
        self.proxy.setSourceModel(self.model)
        self.avg_model = FrameModel(group_average_frame(table)[["group", "count"] + columns], self.catalogue)
        self.averages.setModel(self.avg_model)
        for view in (self.exams, self.averages):
            view.resizeColumnsToContents()
        self.exams.selectionModel().selectionChanged.connect(self._selection_changed)
        self._selection_changed()

    def _exam_at(self, proxy_index) -> str:
        return str(self.model.frame.iloc[self.proxy.mapToSource(proxy_index).row()]["exam_id"])

    def selected(self) -> list[str]:
        return [self._exam_at(i) for i in self.exams.selectionModel().selectedRows()]

    def select(self, exam_ids: list[str]) -> None:
        """Select rows by examination name (used by tests)."""
        self.exams.clearSelection()
        mode = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        for row in range(self.proxy.rowCount()):
            index = self.proxy.index(row, 0)
            if self._exam_at(index) in exam_ids:
                self.exams.selectionModel().select(index, mode)

    def _selection_changed(self, *_) -> None:
        n = len(self.selected())
        self.compare.setEnabled(n == 2)
        self.open.setEnabled(n == 1)

    def _compare(self) -> None:
        a, b = self.selected()
        self.compare_requested.emit(a, b)

    def _save(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save table", "all_examinations.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.session.table().to_csv(path, index=False)
        except OSError:
            dialogs.show_error(DataError("The table could not be saved there.",
                                         "Close the file if it is open in Excel, or choose another folder."), self)
