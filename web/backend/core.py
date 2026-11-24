"""Finds the desktop app's `palpation` package, so the web app and the desktop app
use exactly the same loading, processing, metrics and report code.

In the repo the desktop app sits next to this folder as `desktop/`. Set
PALPATION_CORE to the folder that contains the `palpation` package if it moves.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# the desktop app folder: "desktop" in the repo, "palpation-v2" on the machine it was built on
_found = next((p for p in (ROOT.parent / "desktop", ROOT.parent / "palpation-v2") if (p / "palpation").is_dir()),
              ROOT.parent / "desktop")
CORE = Path(os.environ.get("PALPATION_CORE", _found))
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from palpation import analysis, config, io, metrics, processing, report, technique  # noqa: E402,F401
from palpation.errors import DataError, PalpationError  # noqa: E402,F401

STUDY_FOLDER = io.default_data_folder()      # data/real inside the desktop app folder
