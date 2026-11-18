"""Start the Palpation Review app.  Usage: python main.py [folder or csv file]"""

import sys

import pyqtgraph as pg
from PySide6.QtWidgets import QApplication

from palpation import config, io
from palpation.ui import dialogs
from palpation.ui.main_window import MainWindow
from palpation.ui.theme import apply_light_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    apply_light_theme(app)
    pg.setConfigOptions(antialias=True)
    dialogs.install_excepthook()
    window = MainWindow()
    window.show()
    start = sys.argv[1] if len(sys.argv) > 1 else io.default_data_folder()
    window.open_path(start)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
