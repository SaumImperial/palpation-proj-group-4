"""Palpation Review as a desktop app: the FastAPI backend and the built front end in one window.

The packaged app (see build.py) runs this file. To try it from the repository without packaging:

    PALPATION_DESKTOP=1 npx next build          (writes the front end to out/)
    .venv-desktop/bin/python desktop/launcher.py

The backend listens on 127.0.0.1 only, on a port the system picks, so it never clashes with
another program. Sign-in uses the accounts in data/users.json, which is packaged with the app.
The recordings are not packaged: the user chooses their data folder and the app opens it again
next time. Settings and the log are kept in the user's own app-data folder.
"""

from __future__ import annotations

import html
import json
import logging
import multiprocessing
import os
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

APP_NAME = "Palpation Review"
FROZEN = getattr(sys, "frozen", False)
REPO = Path(__file__).resolve().parents[1]
BUNDLE = Path(getattr(sys, "_MEIPASS", REPO))          # where the packaged files are
WEB_DIR = BUNDLE / "web" if FROZEN else REPO / "out"
USERS_FILE = BUNDLE / "data" / "users.json"

log = logging.getLogger("palpation.desktop")

PAGE = """<!doctype html><meta charset="utf-8">
<body style="margin:0;height:100vh;display:grid;place-items:center;background:#f3f5f8;color:#18202a;
font:16px -apple-system,'Segoe UI',sans-serif"><div style="max-width:520px;text-align:center">{}</div></body>"""
STARTING = PAGE.format("<strong>Palpation Review</strong><p style='color:#5f6b7a'>Starting&hellip;</p>")


def settings_folder() -> Path:
    """Where this user's settings and log live (Application Support on a Mac, AppData on Windows)."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    folder = base / APP_NAME
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def start_logging(folder: Path) -> Path:
    """Log to palpation.log in the settings folder (a new one each start)."""
    path = folder / "palpation.log"
    stream = open(path, "w", encoding="utf-8", buffering=1)
    handlers = [logging.StreamHandler(stream)]
    if not FROZEN:
        handlers.append(logging.StreamHandler())       # also in the terminal when run from the repo
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=handlers)
    # a packaged Windows app has no console, so stray prints and errors go to the log too
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream
    return path


def last_folder(settings: Path) -> Path | None:
    """The data folder opened last time, if it is still there."""
    try:
        folder = Path(json.loads(settings.read_text())["data_folder"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return folder if folder.is_dir() else None


def is_data_folder(folder: Path) -> bool:
    """True if the lab's version folders ("raw data", ...) are inside, directly or in Backup/."""
    from api import config
    return any((parent / name).is_dir() for name, _ in config.VERSIONS.values()
               for parent in (folder, folder / config.VERSIONS_PARENT))


def follow_open_folder(store, settings: Path) -> None:
    """When the user opens a data folder, use its model/ and videos/ too, and open it again next time."""
    from api import config
    from api.ml import route_model

    def opened(path: Path) -> None:
        path = Path(path)
        if not path.is_dir():
            return
        # a version folder ("raw data") was picked: the data folder is the one around it
        folder = path if is_data_folder(path) else path.parent if is_data_folder(path.parent) else None
        if folder is None:
            return
        if folder.resolve() != config.DATA_DIR.resolve():
            config.use_data_dir(folder)
            store.route_model = route_model.load(config.MODEL_DIR)
            log.info("Data folder is now %s", folder)
        try:
            settings.write_text(json.dumps({"data_folder": str(folder)}, indent=2))
        except OSError:
            log.warning("Could not remember the data folder in %s", settings)

    store.on_open = opened


def start_server(app) -> int:
    """Run the backend in a background thread on a free local port; the port, once it is ready."""
    import uvicorn

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))             # 0: the system picks a free port
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False,
                                           loop="asyncio", http="h11", ws="none"))
    threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True).start()
    for _ in range(600):
        if server.started:
            return port
        time.sleep(0.05)
    raise RuntimeError("The backend did not start within 30 seconds.")


def boot(window, settings: Path, log_path: Path) -> None:
    """Load the backend (slow: numpy, pandas, scikit-learn), then show the app in the window."""
    try:
        from api.index import app
        follow_open_folder(app.state.store, settings)
        port = start_server(app)
        log.info("Serving on http://127.0.0.1:%d", port)
        window.load_url(f"http://127.0.0.1:{port}/")
    except Exception:
        log.exception("Palpation Review could not start")
        window.load_html(PAGE.format(
            "<strong>Palpation Review could not start.</strong>"
            f"<p style='color:#5f6b7a'>The details are in {html.escape(str(log_path))}</p>"))


def main() -> None:
    multiprocessing.freeze_support()
    if not FROZEN:
        sys.path.insert(0, str(REPO))
    folder = settings_folder()
    log_path = start_logging(folder)
    settings = folder / "settings.json"

    # the backend reads these when it is imported, so they are set first
    os.environ["PALPATION_WEB_DIR"] = str(WEB_DIR)
    os.environ["PALPATION_USERS_FILE"] = str(USERS_FILE)
    os.environ.setdefault("PALPATION_SECRET", secrets.token_hex(32))      # sign-ins last until the app closes
    os.environ.setdefault("PALPATION_DATA_DIR", str(last_folder(settings) or Path.home()))
    if not (WEB_DIR / "index.html").is_file():
        sys.exit(f"The front end is missing from {WEB_DIR}. Build it first: PALPATION_DESKTOP=1 npx next build")

    import webview
    webview.settings["ALLOW_DOWNLOADS"] = True      # PDF reports, the reports zip and CSV tables
    window = webview.create_window(APP_NAME, html=STARTING, width=1440, height=900,
                                   min_size=(1024, 680), maximized=True)
    webview.start(boot, (window, settings, log_path), debug=os.environ.get("PALPATION_DEBUG") == "1")


if __name__ == "__main__":
    main()
