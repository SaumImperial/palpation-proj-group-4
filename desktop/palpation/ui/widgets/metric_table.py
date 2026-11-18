"""A read-only table of metrics in columns, with an optional difference column."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from ...metrics import MetricInfo


def format_value(value, info: MetricInfo, signed: bool = False) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "never" if info.key.endswith("_first_s") and not signed else "–"
    text = f"{value:+.{info.decimals}f}" if signed else f"{value:.{info.decimals}f}"
    return f"{text} {info.unit}".strip() if info.unit in ("%", "s") else text


class MetricTable(QTableWidget):
    def __init__(self):
        super().__init__()
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.verticalHeader().hide()
        self.setAlternatingRowColors(True)

    def fill(self, catalogue: list[MetricInfo], columns: dict[str, dict | None], difference: tuple[str, str] | None = None,
             difference_title: str = "Difference") -> None:
        """columns = {heading: metrics dict}. difference = (heading_a, heading_b) adds a 'b minus a' column."""
        heads = ["Measure", *columns] + ([difference_title] if difference else [])
        self.clear()
        self.setColumnCount(len(heads))
        self.setHorizontalHeaderLabels(heads)
        groups = list(dict.fromkeys(i.group for i in catalogue))
        self.setRowCount(len(catalogue) + len(groups))
        row = 0
        for group in groups:
            title = QTableWidgetItem(group)
            font = QFont(); font.setBold(True)
            title.setFont(font)
            title.setBackground(QColor("#e8edf3"))
            self.setItem(row, 0, title)
            self.setSpan(row, 0, 1, len(heads))
            row += 1
            for info in (i for i in catalogue if i.group == group):
                self.setItem(row, 0, QTableWidgetItem(info.label))
                for col, values in enumerate(columns.values(), start=1):
                    self._number(row, col, format_value((values or {}).get(info.key), info))
                if difference:
                    a, b = ((columns[h] or {}).get(info.key) for h in difference)
                    diff = None if a is None or b is None else b - a
                    self._number(row, len(heads) - 1, format_value(diff, info, signed=True))
                row += 1
        self.horizontalHeader().setStretchLastSection(True)
        for col in range(len(heads) - 1):
            self.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeToContents)

    def _number(self, row: int, col: int, text: str) -> None:
        item = QTableWidgetItem(text)
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setItem(row, col, item)
