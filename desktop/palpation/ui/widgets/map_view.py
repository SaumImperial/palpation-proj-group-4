"""Top-down map of the model: shaded surface, breast outlines, heat overlay, finger paths."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt

from ... import config
from ...metrics import CoverageGrid
from ...model import Geometry, Surface
from ...processing import force_level
from .. import colours


class MapView(pg.PlotWidget):
    """Screen x = Z (across the chest), screen y = X (head at the top)."""

    def __init__(self, title: str = ""):
        super().__init__(background="w")
        item = self.getPlotItem()
        item.setTitle(title, color="#333", size="10pt")
        item.hideAxis("bottom"); item.hideAxis("left"); item.hideButtons()
        item.setMenuEnabled(False)
        self.setMouseEnabled(False, False)
        self.setAspectLocked(True)
        self.invertY(True)
        self.setMinimumSize(260, 220)

        self._surface = pg.ImageItem(axisOrder="row-major")
        self._heat = pg.ImageItem(axisOrder="row-major")
        self._ghost = pg.PlotCurveItem(pen=pg.mkPen(config.GHOST_COLOUR, width=1.5, style=Qt.DashLine), connect="finite")
        self._trails = {h: pg.PlotCurveItem(pen=pg.mkPen(c, width=2.5), connect="finite")
                        for h, c in config.HAND_COLOURS.items()}
        self._fingers = pg.ScatterPlotItem(pxMode=True)
        for z, it in enumerate([self._surface, self._heat, self._ghost, *self._trails.values()]):
            it.setZValue(z)
            self.addItem(it)
        self._fingers.setZValue(50)
        self.addItem(self._fingers)
        self._outline_items: list = []
        self._lump_items: list = []

    def set_scene(self, geometry: Geometry, surface: Surface | None, grid: CoverageGrid) -> None:
        """Draw the fixed background for a dataset."""
        for it in self._outline_items + self._lump_items:
            self.removeItem(it)
        self._outline_items, self._lump_items = [], []
        self._grid_rect = QRectF(grid.z0, grid.x0, grid.nz * grid.cell, grid.nx * grid.cell)

        if surface is not None:
            dx, dz = surface.x[1] - surface.x[0], surface.z[1] - surface.z[0]
            self._surface.setImage(colours.hillshade(surface.height, surface.x, surface.z, surface.body), levels=None)
            self._surface.setRect(QRectF(surface.z[0] - dz / 2, surface.x[0] - dx / 2,
                                         dz * len(surface.z), dx * len(surface.x)))
        self._surface.setVisible(surface is not None)

        ang = np.linspace(0, 2 * np.pi, 90)
        pen = pg.mkPen("#444", width=1.5)
        thin = pg.mkPen("#444", width=1, style=Qt.DotLine)
        for b in geometry.breasts.values():
            parts = [(b.centre_z + b.radius * np.cos(ang), b.centre_x + b.radius * np.sin(ang), pen),
                     ([b.centre_z - b.radius, b.centre_z + b.radius], [b.centre_x, b.centre_x], thin),
                     ([b.centre_z, b.centre_z], [b.centre_x - b.radius, b.centre_x + b.radius], thin)]
            for zs, xs, p in parts:
                self._outline_items.append(self.plot(zs, xs, pen=p))
            label = pg.TextItem(b.label, color="#333", anchor=(0.5, 1))
            label.setPos(b.centre_z, b.centre_x - b.radius - 2)
            self.addItem(label)
            self._outline_items.append(label)
        for lump in geometry.lumps:
            ring = self.plot(lump.z + lump.radius * np.cos(ang), lump.x + lump.radius * np.sin(ang),
                             pen=pg.mkPen(config.LUMP_COLOUR, width=2))
            text = pg.TextItem(str(lump.lump_id), color=config.LUMP_COLOUR, anchor=(0.5, 0.5))
            text.setPos(lump.z, lump.x)
            self.addItem(text)
            self._lump_items += [ring, text]
        for it in self._outline_items + self._lump_items:
            it.setZValue(20)
        self.setRange(self._grid_rect.adjusted(-15, -22, 15, 12), padding=0)
        self.clear_dynamic()

    def show_lumps(self, visible: bool) -> None:
        for it in self._lump_items:
            it.setVisible(visible)

    def clear_dynamic(self) -> None:
        self.set_heat(None)
        self.set_ghost(None, None)
        self.set_trails({})
        self.set_fingers([])

    def set_heat(self, rgba: np.ndarray | None, rect: QRectF | None = None) -> None:
        """Overlay picture. It covers the coverage grid unless another rectangle is given."""
        self._heat.setVisible(rgba is not None)
        if rgba is not None:
            self._heat.setImage(rgba, levels=None)
            self._heat.setRect(rect or self._grid_rect)

    def set_ghost(self, x, z) -> None:
        self._ghost.setData(z, x) if x is not None else self._ghost.setData([], [])

    def set_trails(self, trails: dict[int, tuple[np.ndarray, np.ndarray]]) -> None:
        """trails[hand] = (x, z) arrays; NaN breaks the line."""
        for h, curve in self._trails.items():
            if h in trails:
                curve.setData(trails[h][1], trails[h][0])
            else:
                curve.setData([], [])

    def set_fingers(self, fingers: list[tuple[int, float, float, float]]) -> None:
        """fingers = [(hand, x, z, force)]. Dot colour shows pressure level, size grows with force."""
        spots = []
        for hand, x, z, force in fingers:
            level = force_level(force)
            spots.append({"pos": (z, x), "size": 11 + 16 * float(np.clip(force, 0, 1.2)),
                          "brush": pg.mkBrush(config.LEVEL_COLOURS[level]),
                          "pen": pg.mkPen(config.HAND_COLOURS[hand], width=2.5)})
        self._fingers.setData(spots)


LEGEND_HTML = (
    "<span style='color:{h1}'>&#9679;</span> left finger path &nbsp; "
    "<span style='color:{h2}'>&#9679;</span> right finger path &nbsp;|&nbsp; pressure: "
    "<span style='color:{l}'>&#9679;</span> light "
    "<span style='color:{m}'>&#9679;</span> medium "
    "<span style='color:{d}'>&#9679;</span> deep &nbsp;|&nbsp; "
    "<span style='color:#238b45'>&#9632;</span> examined "
    "<span style='color:{miss}'>&#9632;</span> missed"
).format(h1=config.HAND_COLOURS[1], h2=config.HAND_COLOURS[2], l=config.LEVEL_COLOURS["light"],
         m=config.LEVEL_COLOURS["medium"], d=config.LEVEL_COLOURS["deep"], miss=config.MISSED_COLOUR)
