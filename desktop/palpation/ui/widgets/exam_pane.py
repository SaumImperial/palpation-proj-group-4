"""One examination on screen: map(s) plus pressure plot, driven by a time value.

Used once in the review view and twice in the comparison view.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget

from ... import config
from ...processing import HANDS
from .. import colours
from ..session import ExamData, Session
from .map_view import LEGEND_HTML, MapView
from .pressure_plot import PressurePlot

RECENT, COVERAGE = "recent", "coverage"


class ExamPane(QWidget):
    seek = Signal(float)

    def __init__(self, session: Session, single_map: bool = False):
        super().__init__()
        self.session = session
        self.data: ExamData | None = None
        self.show_missed = True
        self.coverage_follows = single_map      # False = coverage map shows the whole examination
        self.show_pad = False                   # True = the live map shows the pressure pad instead of finger heat
        self.pad = None
        self._time, self._trail = 0.0, config.DEFAULT_TRAIL_S
        self._drawn: dict = {}

        self.maps: dict[MapView, str] = {MapView(): RECENT}
        if not single_map:
            self.maps[MapView()] = COVERAGE
        self.plot = PressurePlot()
        self.plot.seek.connect(self.seek)
        legend = QLabel(LEGEND_HTML)
        legend.setAlignment(Qt.AlignCenter)

        map_row = QWidget()
        row = QHBoxLayout(map_row)
        row.setContentsMargins(0, 0, 0, 0)
        for m in self.maps:
            row.addWidget(m)
        split = QSplitter(Qt.Vertical)
        split.addWidget(map_row)
        split.addWidget(self.plot)
        split.setStretchFactor(0, 3); split.setStretchFactor(1, 1)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(split, 1)
        box.addWidget(legend)
        self._retitle()

    # what to show
    def set_scene(self) -> None:
        """Call after a new dataset is loaded."""
        d = self.session.dataset
        for m in self.maps:
            m.set_scene(d.geometry, d.surface, self.session.grid)
        self.set_exam(None)

    def set_exam(self, exam_id: str | None) -> None:
        self.data = self.session.data(exam_id) if exam_id else None
        self.pad = self.session.pad(exam_id) if exam_id else None
        self._drawn = {}
        if self.data is None:
            self.plot.set_exam(None)
            for m in self.maps:
                m.clear_dynamic()
            return
        s = self.data.proc.samples
        self._t = s["t"].to_numpy()
        self._hand = {h: tuple(s[f"{c}{h}"].to_numpy() for c in "xzf") for h in HANDS}
        labels = {k: b.label for k, b in self.session.dataset.geometry.breasts.items()}
        self.plot.set_exam(self.data.proc, labels)
        self.set_time(0.0, self._trail)

    def set_map_mode(self, mode: str) -> None:
        """For a single-map pane: switch between last X seconds and coverage."""
        for m in self.maps:
            self.maps[m] = mode
        self._retitle()
        self.refresh()

    def set_lumps_visible(self, on: bool) -> None:
        for m in self.maps:
            m.show_lumps(on)

    def set_ghost(self, exam_id: str | None) -> None:
        """Faint reference path (for example a senior's) behind the live map."""
        x = z = None
        if exam_id:
            s = self.session.data(exam_id).proc.samples
            on = s["contact"].to_numpy()
            x, z = np.where(on, s["ax"], np.nan), np.where(on, s["az"], np.nan)
        for m in self.maps:
            m.set_ghost(x, z)

    def refresh(self) -> None:
        self._drawn = {}
        self.set_time(self._time, self._trail)

    def _retitle(self) -> None:
        for m, mode in self.maps.items():
            if mode == RECENT and self._pad_on:
                text = "Pressure pad under the model, right now"
            elif mode == RECENT:
                text = f"Last {self._trail:g} seconds"
            else:
                text = "Coverage so far" if self.coverage_follows else "Coverage: whole examination"
            m.getPlotItem().setTitle(text, color="#333", size="10pt")

    @property
    def _pad_on(self) -> bool:
        return self.show_pad and self.pad is not None

    def _pad_rect(self) -> QRectF:
        p = self.session.dataset.geometry.pad
        return QRectF(p.z0, p.x0, p.cols * p.pitch_mm, p.rows * p.pitch_mm)

    # playback
    def set_time(self, t: float, trail: float) -> None:
        if trail != self._trail:
            self._trail = trail
            self._retitle()
        self._time = t
        if self.data is None:
            return
        self.plot.set_time(t)
        ts = self._t
        i1 = int(np.searchsorted(ts, t, "right"))
        i0 = int(np.searchsorted(ts, t - trail, "left"))
        now = {h: tuple(float(np.interp(t, ts, a)) for a in self._hand[h]) for h in HANDS}
        fingers = [(h, *now[h]) for h in HANDS]
        trails = {h: (np.append(self._hand[h][0][i0:i1], now[h][0]),
                      np.append(self._hand[h][1][i0:i1], now[h][1])) for h in HANDS}
        grid, samples = self.session.grid, self.data.proc.samples

        for m, mode in self.maps.items():
            m.set_fingers(fingers)
            m.set_trails(trails if mode == RECENT else {})
            # the heat picture only changes when a new 10 Hz sample enters or leaves
            if mode == RECENT and self._pad_on:
                key = ("pad", i1)
            elif mode == RECENT:
                key = (mode, i0, i1)
            else:
                key = (mode, i1 if self.coverage_follows else -1, self.show_missed)
            if self._drawn.get(m) == key:
                continue
            self._drawn[m] = key
            if mode == RECENT and self._pad_on:
                m.set_heat(colours.pad_rgba(self.pad.frames[max(i1 - 1, 0)]), self._pad_rect())
            elif mode == RECENT:
                m.set_heat(colours.recent_rgba(grid.dwell(samples.iloc[i0:i1])))
            else:
                dwell = grid.dwell(samples.iloc[:i1]) if self.coverage_follows else self.data.dwell
                m.set_heat(colours.coverage_rgba(dwell, grid.any_breast, self.show_missed))

    def readout(self) -> dict:
        """Numbers for 'right now', for labels beside the pane."""
        if self.data is None:
            return {}
        t, grid = self._time, self.session.grid
        forces = {h: float(np.interp(t, self._t, self._hand[h][2])) for h in HANDS}
        phase = next((p.breast for p in self.data.proc.phases if p.t_start <= t <= p.t_end), "")
        return {"forces": forces, "phase": phase,
                "coverage_pct": grid.percent(self.data.first_touch <= t, grid.any_breast)}
