"""Message boxes. Users never see a stack trace; details go to error.log."""

from __future__ import annotations

import traceback
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from .. import config
from ..errors import PalpationError

LOG_FILE = Path(__file__).resolve().parent.parent.parent / "error.log"
quiet = False      # tests set this so no box blocks them
seen: list[BaseException] = []   # every error shown, so tests can check there were none


def show_error(err: BaseException, parent=None) -> None:
    seen.append(err)
    if isinstance(err, PalpationError):
        text, detail = err.message, err.hint
    else:
        text = "Something unexpected went wrong."
        detail = f"Your data has not been changed. If it keeps happening, send the file '{LOG_FILE.name}' to the team."
        _log(err)
    if quiet or QApplication.instance() is None:
        return
    box = QMessageBox(QMessageBox.Warning, config.APP_NAME, text, QMessageBox.Ok, parent)
    box.setInformativeText(detail)
    box.exec()


def show_info(text: str, detail: str = "", parent=None) -> None:
    if quiet:
        return
    box = QMessageBox(QMessageBox.Information, config.APP_NAME, text, QMessageBox.Ok, parent)
    box.setInformativeText(detail)
    box.exec()


def _log(err: BaseException) -> None:
    try:
        with LOG_FILE.open("a") as fh:
            fh.write("".join(traceback.format_exception(type(err), err, err.__traceback__)) + "\n")
    except OSError:
        pass


def install_excepthook() -> None:
    """Turn any uncaught error (including inside button handlers) into a message box."""
    import sys
    sys.excepthook = lambda kind, err, tb: show_error(err.with_traceback(tb))
