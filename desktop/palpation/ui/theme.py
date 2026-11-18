"""One light look on every computer, so our colours work in macOS dark mode and on Windows."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def apply_light_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    p = QPalette()
    for role, colour in ((QPalette.Window, "#f3f4f6"), (QPalette.WindowText, "#1f2328"),
                         (QPalette.Base, "#ffffff"), (QPalette.AlternateBase, "#f6f7f9"),
                         (QPalette.Text, "#1f2328"), (QPalette.Button, "#e9ebee"),
                         (QPalette.ButtonText, "#1f2328"), (QPalette.ToolTipBase, "#ffffff"),
                         (QPalette.ToolTipText, "#1f2328"), (QPalette.Highlight, "#2f6fb5"),
                         (QPalette.HighlightedText, "#ffffff"), (QPalette.PlaceholderText, "#8a9099")):
        p.setColor(role, QColor(colour))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor("#a0a5ad"))
    app.setPalette(p)
    app.setStyleSheet("QToolBar { spacing: 8px; padding: 4px; } QTabBar::tab { padding: 6px 14px; }")
