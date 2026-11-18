"""Starts the real app without a screen and clicks through it."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from palpation import config, io
from palpation.ui import dialogs
from palpation.ui.main_window import MainWindow


REAL = io.default_data_folder()
pytestmark = pytest.mark.skipif(not (REAL / config.VERSIONS_PARENT).is_dir(),
                                reason="the study data is not in data/real on this computer")


@pytest.fixture(scope="module")
def window():
    app = QApplication.instance() or QApplication([])
    dialogs.quiet = True
    dialogs.install_excepthook()
    dialogs.seen.clear()
    win = MainWindow()
    win.show()
    assert win.open_path(REAL)
    app.processEvents()
    yield win
    win.close()


def test_study_data_loads_into_review(window):
    review = window.review
    assert review.exam_box.count() == 14 and review.exam_id == "ID002"
    assert window.session.version == "raw" and window.version.currentData() == "raw"
    assert review.clock.span > 100
    assert not review.lumps.isEnabled()                      # no lump positions in the study data
    assert not dialogs.seen


def test_playback_scrub_and_options(window):
    review, app = window.review, QApplication.instance()
    review.show_exam("ID009")
    for fraction in (0.1, 0.5, 1.0):
        review.clock.seek(review.clock.span * fraction)
    assert "Area palpated so far" in review.now.text()
    review.clock.play(); app.processEvents(); review.clock.pause()
    for box in (review.follow, review.missed):
        box.toggle()
    review.bar.trail.setValue(30)
    review.jump.menu().actions()[0].trigger()
    full = review.clock.span
    window.trim.setChecked(True)
    assert review.exam_id == "ID009" and review.clock.span < full - 10
    window.trim.setChecked(False)
    assert not dialogs.seen


@pytest.mark.skipif(set(io.available_versions(REAL)) != set(config.VERSIONS),
                    reason="the filtered versions are not in data/real on this computer")
def test_switching_version_reloads(window):
    window.version.setCurrentIndex(window.version.findData("maf"))
    assert window.session.version == "maf" and window.review.exam_box.count() == 14
    assert "moving average" in window.status.text()
    window.version.setCurrentIndex(window.version.findData("hff"))
    assert window.review.exam_box.count() == 6               # only the full-precision copies load
    assert len(window.session.dataset.problems) == 10        # 9 low-precision copies and test10.csv
    window.version.setCurrentIndex(window.version.findData("raw"))
    assert window.review.exam_box.count() == 14 and not dialogs.seen


def test_bad_folder_shows_message_not_crash(window, tmp_path):
    assert window.open_path(tmp_path) is False
    assert len(dialogs.seen) == 1 and "No recording CSV" in dialogs.seen[0].message
    assert window.review.exam_box.count() == 14            # previous data still there
    dialogs.seen.clear()


def test_comparison_links_two_examinations(window):
    compare = window.compare
    window.tabs.setCurrentWidget(compare)
    compare.open_pair("ID014", "ID007")
    a, b = (p.data.proc.duration for p in compare.panes)
    compare.clock.seek(compare.clock.span)                   # seconds: the shorter one stops at its end
    assert abs(compare.panes[0]._time - a) < 1e-6 and abs(compare.panes[1]._time - b) < 1e-6
    compare.align.setCurrentIndex(1)                         # percent: both reach half way together
    compare.clock.seek(50.0)
    assert abs(compare.panes[0]._time - a / 2) < 1e-6 and abs(compare.panes[1]._time - b / 2) < 1e-6
    compare.mode.setCurrentIndex(1)
    assert compare.table.columnCount() == 4 and compare.table.rowCount() > 20
    compare.align.setCurrentIndex(0)
    assert not dialogs.seen


def test_summary_and_pdf_without_a_senior_average(window, tmp_path):
    summary = window.summary
    window.tabs.setCurrentWidget(summary)
    summary.show_exam("ID014")
    heads = [summary.table.horizontalHeaderItem(c).text() for c in range(summary.table.columnCount())]
    assert heads[:2] == ["Measure", "This examination"]
    assert "<li" in summary.tips.text()
    out = summary.export_to(tmp_path / "ID014.pdf")
    assert out.read_bytes()[:4] == b"%PDF"
    assert not dialogs.seen


def test_table_sorts_and_opens_comparison(window):
    table = window.table
    window.tabs.setCurrentWidget(table)
    assert table.proxy.rowCount() == 14 and table.avg_model.rowCount() >= 1
    column = list(table.model.frame.columns).index("coverage_total_pct")
    table.exams.sortByColumn(column, Qt.AscendingOrder)
    shown = [float(table.proxy.index(r, column).data()) for r in range(14)]
    assert shown == sorted(shown)
    table.group_box.setCurrentIndex(table.group_box.findData("all"))
    table.select(["ID002", "ID010"])
    assert table.compare.isEnabled()
    table.compare.click()
    assert window.tabs.currentWidget() is window.compare
    assert {b.currentData() for b in window.compare.boxes} == {"ID002", "ID010"}
    assert not dialogs.seen


def test_3d_view_plays(window):
    view = window.model3d
    window.tabs.setCurrentWidget(view)
    view.show_exam("ID005")
    view.clock.seek(view.clock.span / 2)
    QApplication.instance().processEvents()
    assert view.data.exam.exam_id == "ID005"
    assert not dialogs.seen


def test_pressure_pad_overlay(window):
    app, review = QApplication.instance(), window.review
    window.tabs.setCurrentWidget(review)
    review.show_exam("ID002")
    assert not review.pad.isEnabled()                        # raw ID002 has blank pad columns
    review.show_exam("ID014")
    assert review.pad.isEnabled() and review.pane.pad is not None
    review.pad.setChecked(True)
    pressing = review.pane.data.proc.samples.query("contact")["t"].iloc[200]
    review.clock.seek(float(pressing)); app.processEvents()
    left_map = next(iter(review.pane.maps))
    assert "Pressure pad" in left_map.getPlotItem().titleLabel.text
    assert left_map._heat.image[..., 3].max() > 0           # something is drawn under the finger
    review.pad.setChecked(False); app.processEvents()
    assert "Last" in left_map.getPlotItem().titleLabel.text
