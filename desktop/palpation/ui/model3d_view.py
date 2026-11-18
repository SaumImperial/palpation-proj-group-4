"""3D view of the model surface with the finger path and current finger positions."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import config
from ..processing import HANDS, force_level
from . import colours
from .session import Session
from .widgets.playback import PlaybackBar, PlaybackClock

LIFT_MM = 3.0      # draw paths just above the skin so they are not hidden by it
STEP = 2           # use every 2nd height-map cell: plenty for display


def to_gl(x, y, z) -> np.ndarray:
    """Tracker frame (X head-to-feet, Y height, Z across) -> screen frame (right, away, up)."""
    return np.column_stack([np.asarray(z, float), -np.asarray(x, float), np.asarray(y, float) + LIFT_MM])


class Model3DView(QWidget):
    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.clock = PlaybackClock()
        self.bar = PlaybackBar(self.clock)
        self.exam_box = QComboBox()
        self.exam_box.setMinimumWidth(260)
        self.data = None
        self.gl = None

        top = QHBoxLayout()
        top.addWidget(QLabel("Examination:"))
        top.addWidget(self.exam_box)
        top.addWidget(QLabel("Drag to rotate, scroll to zoom. Thin line = whole path while touching; "
                             "thick line = last X seconds."))
        top.addStretch(1)
        box = QVBoxLayout(self)
        box.addLayout(top)
        try:
            self._build_scene()
            box.addWidget(self.gl, 1)
        except Exception:
            # no usable graphics driver: the rest of the app still works
            self.gl = None
            note = QLabel("The 3D view is not available on this computer (no OpenGL graphics).\n"
                          "All other tabs work normally.")
            note.setAlignment(Qt.AlignCenter)
            box.addWidget(note, 1)
        box.addWidget(self.bar)

        self.exam_box.currentIndexChanged.connect(self._exam_chosen)
        self.clock.position_changed.connect(self._tick)
        self.bar.trail_changed.connect(lambda _: self._tick(self.clock.position))
        QShortcut(QKeySequence(Qt.Key_Space), self, self.clock.toggle)
        session.dataset_changed.connect(self._dataset_changed)

    def _build_scene(self) -> None:
        import pyqtgraph.opengl as gl
        self._gl = gl
        self.gl = gl.GLViewWidget()
        self.gl.setBackgroundColor("#f4f4f4")
        self.gl.setMinimumHeight(300)
        self.surface_item = None
        self.full = {h: gl.GLLinePlotItem(width=1.5, antialias=True, mode="lines", glOptions="opaque") for h in HANDS}
        self.trail = {h: gl.GLLinePlotItem(width=4.0, antialias=True, glOptions="opaque") for h in HANDS}
        self.dots = gl.GLScatterPlotItem(size=16, pxMode=True)
        self.dots.setGLOptions("opaque")
        for item in (*self.full.values(), *self.trail.values(), self.dots):
            self.gl.addItem(item)

    def show_exam(self, exam_id: str) -> None:
        self.exam_box.setCurrentIndex(max(self.exam_box.findData(exam_id), 0))

    def _dataset_changed(self) -> None:
        self.clock.pause()
        keep = self.exam_box.currentData()
        d = self.session.dataset
        if self.gl is not None:
            if self.surface_item is not None:
                self.gl.removeItem(self.surface_item)
                self.surface_item = None
            if d.surface is not None:
                s = d.surface
                shade = colours.hillshade(s.height, s.x, s.z, None)[::STEP, ::STEP] / 255.0
                # surface item wants z[i, j] at (x[i], y[j]) with both axes increasing
                height = s.height[::STEP, ::STEP].T[:, ::-1]
                self.surface_item = self._gl.GLSurfacePlotItem(
                    x=s.z[::STEP], y=-s.x[::STEP][::-1], z=height,
                    colors=np.ascontiguousarray(shade.transpose(1, 0, 2)[:, ::-1]), shader=None, smooth=True)
                self.gl.addItem(self.surface_item)
            centre = np.mean([[b.centre_z, -b.centre_x] for b in d.geometry.breasts.values()], axis=0)
            self.gl.setCameraPosition(pos=None, distance=560, elevation=62, azimuth=-90)
            self.gl.opts["center"].setX(float(centre[0])); self.gl.opts["center"].setY(float(centre[1]))
            self.gl.opts["center"].setZ(90.0)
        self.exam_box.blockSignals(True)
        self.exam_box.clear()
        for exam in d.exams:
            self.exam_box.addItem(exam.title, exam.exam_id)
        self.exam_box.setCurrentIndex(max(self.exam_box.findData(keep), 0))
        self.exam_box.blockSignals(False)
        self._stale = True
        if self.isVisible():
            self._exam_chosen()

    def showEvent(self, event) -> None:
        if getattr(self, "_stale", False):
            self._exam_chosen()
        super().showEvent(event)

    def _exam_chosen(self) -> None:
        exam_id = self.exam_box.currentData()
        if not exam_id:
            return
        self._stale = False
        self.data = self.session.data(exam_id)
        s = self.data.proc.samples
        self._t = s["t"].to_numpy()
        self._pos = {h: to_gl(s[f"x{h}"], self._on_skin(s[f"x{h}"], s[f"y{h}"], s[f"z{h}"]), s[f"z{h}"])
                     for h in HANDS}
        self._force = {h: s[f"f{h}"].to_numpy() for h in HANDS}
        if self.gl is not None:
            for h in HANDS:
                # segments between consecutive samples where the finger is touching
                on = s[f"contact{h}"].to_numpy()
                both = on[:-1] & on[1:]
                seg = np.stack([self._pos[h][:-1][both], self._pos[h][1:][both]], axis=1).reshape(-1, 3)
                self.full[h].setData(pos=seg if len(seg) else np.zeros((2, 3)),
                                     color=(*[c / 255 for c in colours.rgb(config.HAND_COLOURS[h])], 1.0))
        self.clock.set_span(self.data.proc.duration)

    def _on_skin(self, x, y, z) -> np.ndarray:
        """Finger height for drawing. A pressing finger sinks below the undeformed
        skin and would be hidden, so it is never drawn lower than the surface."""
        surface, y = self.session.dataset.surface, np.asarray(y, float)
        if surface is None:
            return y
        i = np.clip(np.searchsorted(surface.x, x), 1, len(surface.x) - 1)
        j = np.clip(np.searchsorted(surface.z, z), 1, len(surface.z) - 1)
        h = surface.height
        # highest of the four surrounding cells, so slopes never hide the line
        skin = np.maximum(np.maximum(h[i - 1, j - 1], h[i - 1, j]), np.maximum(h[i, j - 1], h[i, j]))
        return np.maximum(y, skin)

    def _tick(self, t: float) -> None:
        if self.gl is None or self.data is None:
            return
        i1 = int(np.searchsorted(self._t, t, "right"))
        i0 = int(np.searchsorted(self._t, t - self.bar.trail_seconds, "left"))
        spots, tints, sizes = [], [], []
        for h in HANDS:
            now = np.array([np.interp(t, self._t, self._pos[h][:, k]) for k in range(3)])
            path = np.vstack([self._pos[h][i0:i1], now])
            if len(path) < 2:
                path = np.vstack([now, now])
            self.trail[h].setData(pos=path, color=(*[c / 255 for c in colours.rgb(config.HAND_COLOURS[h])], 1.0))
            force = float(np.interp(t, self._t, self._force[h]))
            spots.append(now + [0, 0, 2])
            tints.append((*[c / 255 for c in colours.rgb(config.LEVEL_COLOURS[force_level(force)])], 1.0))
            sizes.append(13 + 14 * min(max(force, 0.0), 1.2))
        self.dots.setData(pos=np.array(spots), color=np.array(tints), size=np.array(sizes))
