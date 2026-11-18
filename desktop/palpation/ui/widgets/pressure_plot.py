"""Pressure against time with light / medium / deep bands and a moving cursor."""

from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal

from ... import config
from ...processing import Processed


class PressurePlot(pg.PlotWidget):
    seek = Signal(float)        # the user clicked or dragged to this time

    def __init__(self):
        super().__init__(background="w")
        item = self.getPlotItem()
        item.setMenuEnabled(False); item.hideButtons()
        self.setMouseEnabled(False, False)
        item.setLabel("left", f"Pressure ({config.FORCE_UNIT})")
        item.setLabel("bottom", "Time (s)")
        self.setYRange(0, config.FORCE_AXIS_MAX, padding=0)
        self.setMinimumHeight(150)

        bands = [("light", config.CONTACT_FORCE, config.LIGHT_MAX_FORCE),
                 ("medium", config.LIGHT_MAX_FORCE, config.MEDIUM_MAX_FORCE),
                 ("deep", config.MEDIUM_MAX_FORCE, config.FORCE_AXIS_MAX)]
        self._band_labels = []
        for name, lo, hi in bands:
            colour = pg.mkColor(config.LEVEL_COLOURS[name]); colour.setAlpha(45)
            band = pg.LinearRegionItem((lo, hi), orientation="horizontal", movable=False,
                                       brush=colour, pen=pg.mkPen(None))
            band.setZValue(-10)
            self.addItem(band)
            text = pg.TextItem(name, color="#555", anchor=(0, 0.5))
            text.setPos(0, (lo + hi) / 2)
            self.addItem(text)
            self._band_labels.append(text)

        self._curves = {h: self.plot(pen=pg.mkPen(c, width=1.5)) for h, c in config.HAND_COLOURS.items()}
        self._phase_lines: list = []
        self._cursor = pg.InfiniteLine(0, angle=90, movable=True, pen=pg.mkPen("#111", width=2))
        self._cursor.sigDragged.connect(lambda line: self.seek.emit(float(line.value())))
        self.addItem(self._cursor)
        self.scene().sigMouseClicked.connect(self._clicked)

    def set_exam(self, proc: Processed | None, breast_labels: dict[str, str] | None = None) -> None:
        for line in self._phase_lines:
            self.removeItem(line)
        self._phase_lines = []
        if proc is None:
            for c in self._curves.values():
                c.setData([], [])
            return
        s = proc.samples
        for h, c in self._curves.items():
            c.setData(s["t"].to_numpy(), s[f"f{h}"].to_numpy())
        self.setXRange(0, max(proc.duration, 1.0), padding=0.01)
        self._cursor.setBounds((0, proc.duration))
        for phase in proc.phases:
            name = (breast_labels or {}).get(phase.breast, phase.breast)
            line = pg.InfiniteLine(phase.t_start, angle=90, movable=False,
                                   pen=pg.mkPen("#777", style=Qt.DashLine), label=name,
                                   labelOpts={"position": 0.93, "color": "#444", "anchors": [(0, 0.5), (0, 0.5)]})
            self.addItem(line)
            self._phase_lines.append(line)

    def set_time(self, t: float) -> None:
        self._cursor.setValue(t)

    def _clicked(self, event) -> None:
        if event.button() == Qt.LeftButton:
            t = self.getPlotItem().vb.mapSceneToView(event.scenePos()).x()
            self.seek.emit(float(t))
