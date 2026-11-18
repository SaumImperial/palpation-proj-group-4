"""Single-examination review: maps, pressure plot, playback, live readout and trainer notes."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel, QMenu, QPlainTextEdit,
                               QToolButton, QVBoxLayout, QWidget)

from .. import config
from ..processing import HANDS, force_level
from .session import Session
from .widgets.exam_pane import ExamPane
from .widgets.playback import PlaybackBar, PlaybackClock, clock_text


class ReviewView(QWidget):
    def __init__(self, session: Session):
        super().__init__()
        self.session = session
        self.clock = PlaybackClock()
        self.pane = ExamPane(session)
        self.bar = PlaybackBar(self.clock)

        self.exam_box = QComboBox()
        self.exam_box.setMinimumWidth(260)
        self.lumps = QCheckBox("Show lumps")
        self.missed = QCheckBox("Highlight missed areas")
        self.missed.setChecked(True)
        self.follow = QCheckBox("Build coverage up during playback")
        self.pad = QCheckBox("Pressure pad")
        self.pad.setToolTip("Show what the pressure pad under the model feels, in place of the finger heat")
        self.ghost_box = QComboBox()
        self.ghost_box.setToolTip("Draw a senior clinician's path as a faint dashed line for comparison")
        self.jump = QToolButton()
        self.jump.setText("Jump to…")
        self.jump.setPopupMode(QToolButton.InstantPopup)
        self.jump.setMenu(QMenu(self.jump))

        top = QHBoxLayout()
        for w in (QLabel("Examination:"), self.exam_box, self.jump, self.lumps, self.missed, self.follow, self.pad,
                  QLabel("Reference path:"), self.ghost_box):
            top.addWidget(w)
        top.addStretch(1)

        self.now = QLabel()
        self.now.setTextFormat(Qt.RichText)
        self.now.setAlignment(Qt.AlignTop)
        self.now.setWordWrap(True)
        now_box = QGroupBox("Right now")
        QVBoxLayout(now_box).addWidget(self.now)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Trainer notes for this examination. Saved automatically and printed on the report.")
        notes_box = QGroupBox("Trainer notes")
        QVBoxLayout(notes_box).addWidget(self.notes)
        side = QVBoxLayout()
        side.addWidget(now_box)
        side.addWidget(notes_box, 1)
        side_widget = QWidget()
        side_widget.setLayout(side)
        side_widget.setFixedWidth(250)

        middle = QHBoxLayout()
        middle.addWidget(self.pane, 1)
        middle.addWidget(side_widget)
        box = QVBoxLayout(self)
        box.addLayout(top)
        box.addLayout(middle, 1)
        box.addWidget(self.bar)

        self._note_timer = QTimer(self, singleShot=True, interval=700)
        self._note_timer.timeout.connect(self._save_note)
        self.notes.textChanged.connect(self._note_timer.start)
        self.exam_box.currentIndexChanged.connect(self._exam_chosen)
        self.ghost_box.currentIndexChanged.connect(lambda: self.pane.set_ghost(self.ghost_box.currentData()))
        self.lumps.toggled.connect(self.pane.set_lumps_visible)
        self.missed.toggled.connect(self._options_changed)
        self.follow.toggled.connect(self._options_changed)
        self.pad.toggled.connect(self._options_changed)
        self.clock.position_changed.connect(self._tick)
        self.bar.trail_changed.connect(lambda _: self._tick(self.clock.position))
        self.pane.seek.connect(self.clock.seek)
        QShortcut(QKeySequence(Qt.Key_Space), self, self.clock.toggle)
        session.dataset_changed.connect(self._dataset_changed)

    @property
    def exam_id(self) -> str | None:
        return self.exam_box.currentData()

    def show_exam(self, exam_id: str) -> None:
        self.exam_box.setCurrentIndex(max(self.exam_box.findData(exam_id), 0))

    def _dataset_changed(self) -> None:
        self.clock.pause()
        keep = self.exam_id
        self.pane.set_scene()
        self.pane.set_lumps_visible(self.lumps.isChecked())
        has_lumps = bool(self.session.dataset.geometry.lumps)
        self.lumps.setEnabled(has_lumps)
        self.lumps.setToolTip("" if has_lumps else "The study data does not say where the lumps are yet.")
        for box in (self.exam_box, self.ghost_box):
            box.blockSignals(True)
            box.clear()
        self.ghost_box.addItem("None", None)
        for exam in self.session.dataset.exams:
            self.exam_box.addItem(exam.title, exam.exam_id)
            if exam.level == "senior":
                self.ghost_box.addItem(exam.exam_id, exam.exam_id)
        for box in (self.exam_box, self.ghost_box):
            box.blockSignals(False)
        self.exam_box.setCurrentIndex(max(self.exam_box.findData(keep), 0))
        self._exam_chosen()

    def _exam_chosen(self) -> None:
        self._save_note()
        exam_id = self.exam_id
        self.pane.set_exam(exam_id)
        self.pane.set_ghost(self.ghost_box.currentData())
        self._note_for = exam_id
        has_pad = self.pane.pad is not None
        self.pad.setEnabled(has_pad)
        problem = self.session.pad_problems.get(exam_id, "This examination has no pressure-pad file.")
        self.pad.setToolTip("Show what the pressure pad under the model feels, in place of the finger heat"
                            if has_pad else problem)
        self.pane._retitle()
        self.notes.blockSignals(True)
        self.notes.setPlainText(self.session.notes.get(exam_id, "") if exam_id else "")
        self.notes.blockSignals(False)
        if exam_id:
            self.clock.set_span(self.pane.data.proc.duration)
            self._fill_jump_menu()

    def _fill_jump_menu(self) -> None:
        """Shortcuts to the teaching moments of this examination."""
        d, geometry = self.pane.data, self.session.dataset.geometry
        s = d.proc.samples
        on = s["contact"].to_numpy()
        first = float(s["t"].to_numpy()[on][0]) if on.any() else None
        entries = [("First touch", first)]
        for phase in d.proc.phases:
            entries.append((f"Start of {geometry.breasts[phase.breast].label.lower()}", phase.t_start))
        for lump in geometry.lumps:
            wait = d.metrics[f"lump{lump.lump_id}_first_s"]
            entries.append((f"First contact with lump {lump.lump_id}",
                            None if np.isnan(wait) or first is None else first + wait))
        menu = self.jump.menu()
        menu.clear()
        for text, t in entries:
            label = f"{text}  ({clock_text(t)})" if t is not None else f"{text}  (never)"
            action = menu.addAction(label)
            action.setEnabled(t is not None)
            if t is not None:
                # start a moment early so the approach is visible
                action.triggered.connect(lambda _=False, t=t: self.clock.seek(max(t - 1.0, 0.0)))

    def _options_changed(self) -> None:
        self.pane.show_missed = self.missed.isChecked()
        self.pane.coverage_follows = self.follow.isChecked()
        self.pane.show_pad = self.pad.isChecked()
        self.pane._retitle()
        self.pane.refresh()

    def _tick(self, t: float) -> None:
        self.pane.set_time(t, self.bar.trail_seconds)
        r = self.pane.readout()
        if not r:
            self.now.setText("No examination loaded.")
            return
        lines = []
        for h in HANDS:
            level = force_level(r["forces"][h])
            word = "not touching" if level == "none" else f"{level} pressure"
            lines.append(f"<b>{config.HAND_NAMES[h]}</b><br>"
                         f"<span style='font-size:15pt; color:{config.LEVEL_COLOURS[level]}'>&#9679;</span> "
                         f"{word} ({r['forces'][h]:.2f})")
        breasts = self.session.dataset.geometry.breasts
        where = breasts[r["phase"]].label if r["phase"] else "between breasts / not examining"
        lines.append(f"<b>Examining</b><br>{where}")
        lines.append(f"<b>Area palpated so far</b><br><span style='font-size:15pt'>{r['coverage_pct']:.0f}%</span>")
        self.now.setText("<br><br>".join(lines))

    def _save_note(self) -> None:
        self._note_timer.stop()
        exam_id = getattr(self, "_note_for", None)
        if exam_id and self.session.dataset and self.notes.toPlainText() != self.session.notes.get(exam_id, ""):
            self.session.set_note(exam_id, self.notes.toPlainText())
