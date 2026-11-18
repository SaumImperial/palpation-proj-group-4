"""Playback clock (the single source of 'now') and the bar of controls that drives it."""

from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QSlider, QWidget

from ... import config


class PlaybackClock(QObject):
    """Position runs from 0 to span. `rate` converts real seconds into position units."""
    position_changed = Signal(float)
    playing_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.span, self.position, self.speed, self.rate = 1.0, 0.0, 1.0, 1.0
        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / config.PLAYBACK_FPS))
        self._timer.timeout.connect(self._tick)
        self._elapsed = QElapsedTimer()

    @property
    def playing(self) -> bool:
        return self._timer.isActive()

    def set_span(self, span: float, rate: float = 1.0) -> None:
        self.pause()
        self.span, self.rate = max(span, 1e-6), rate
        self.seek(0.0)

    def play(self) -> None:
        if self.position >= self.span:
            self.position = 0.0
        self._elapsed.start()
        self._timer.start()
        self.playing_changed.emit(True)

    def pause(self) -> None:
        if self.playing:
            self._timer.stop()
            self.playing_changed.emit(False)

    def toggle(self) -> None:
        self.pause() if self.playing else self.play()

    def seek(self, position: float) -> None:
        self.position = min(max(position, 0.0), self.span)
        self.position_changed.emit(self.position)

    def _tick(self) -> None:
        step = self._elapsed.restart() / 1000.0
        self.seek(self.position + step * self.speed * self.rate)
        if self.position >= self.span:
            self.pause()


def clock_text(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


class PlaybackBar(QWidget):
    """Play / pause, restart, scrub slider, speed, and the 'last X seconds' setting."""
    trail_changed = Signal(float)
    STEPS = 2000

    def __init__(self, clock: PlaybackClock):
        super().__init__()
        self.clock = clock
        self.formatter = lambda pos, span: f"{clock_text(pos)} / {clock_text(span)}"

        self.play_button = QPushButton("▶  Play")
        self.play_button.setMinimumWidth(90)
        self.play_button.setToolTip("Play or pause (space bar)")
        restart = QPushButton("⏮  Start")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self.STEPS)
        self.label = QLabel("0:00 / 0:00")
        self.label.setMinimumWidth(95)
        self.speed = QComboBox()
        for s in config.SPEEDS:
            self.speed.addItem(f"{s:g}× speed", s)
        self.speed.setCurrentIndex(config.SPEEDS.index(1.0))
        self.trail = QDoubleSpinBox()
        self.trail.setRange(1, 600); self.trail.setDecimals(0); self.trail.setSuffix(" s")
        self.trail.setValue(config.DEFAULT_TRAIL_S)
        self.trail.setToolTip("How many seconds of recent finger path and heat to show")

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        for w in (self.play_button, restart, self.slider, self.label, self.speed, QLabel("Show last"), self.trail):
            row.addWidget(w, 1 if w is self.slider else 0)

        self.play_button.clicked.connect(clock.toggle)
        restart.clicked.connect(lambda: clock.seek(0.0))
        self.slider.valueChanged.connect(self._slider_moved)
        self.speed.currentIndexChanged.connect(lambda: setattr(clock, "speed", self.speed.currentData()))
        self.trail.valueChanged.connect(self.trail_changed)
        clock.position_changed.connect(self._show_position)
        clock.playing_changed.connect(lambda on: self.play_button.setText("⏸  Pause" if on else "▶  Play"))

    @property
    def trail_seconds(self) -> float:
        return float(self.trail.value())

    def _slider_moved(self, value: int) -> None:
        self.clock.seek(value / self.STEPS * self.clock.span)

    def _show_position(self, position: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(round(position / self.clock.span * self.STEPS))
        self.slider.blockSignals(False)
        self.label.setText(self.formatter(position, self.clock.span))
