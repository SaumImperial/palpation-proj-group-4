"""Open the computer's own "choose a folder" window (Finder, Explorer, ...) from the backend.

A web page can only hand the server the files inside a folder, never the folder's path. The
backend runs on the same computer as the browser during development, so it opens the window
itself and sends the chosen path back. Each window runs in its own process, so nothing here
touches the server's threads. Returns None when the window is cancelled.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

from .errors import DataError

TIMEOUT_S = 600   # give up if the window is left open for 10 minutes
PROMPT = "Choose the data folder"

_TK = """
import sys, tkinter
from tkinter import filedialog
root = tkinter.Tk(); root.withdraw(); root.attributes("-topmost", True)
print(filedialog.askdirectory(title=sys.argv[1], initialdir=sys.argv[2], mustexist=True) or "")
"""


def _command(start: str) -> list[str]:
    if sys.platform == "darwin":
        script = (f'activate\nPOSIX path of (choose folder with prompt "{PROMPT}" '
                  f'default location (POSIX file "{start}"))')
        return ["osascript", "-e", script]
    if sys.platform == "win32":
        ps = ("Add-Type -AssemblyName System.Windows.Forms;"
              "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
              f"$d.Description = '{PROMPT}'; $d.SelectedPath = '{start}'; $d.ShowNewFolderButton = $false;"
              "$top = New-Object System.Windows.Forms.Form -Property @{TopMost = $true};"
              "if ($d.ShowDialog($top) -eq 'OK') { $d.SelectedPath }")
        return ["powershell", "-NoProfile", "-STA", "-Command", ps]
    if shutil.which("zenity"):
        return ["zenity", "--file-selection", "--directory", f"--title={PROMPT}", f"--filename={start}/"]
    return [sys.executable, "-c", _TK, PROMPT, start]


def choose_folder(start: str) -> str | None:
    """Open the folder window at `start` and wait; the chosen folder's path, or None if cancelled."""
    if os.environ.get("VERCEL"):
        raise DataError("The folder window only works when the app runs on your own computer.",
                        "Type the path or click through the folders below instead.")
    start = start.replace('"', "").replace("'", "")
    # no console window flashing up on Windows, and no stdin to inherit (the desktop app has none)
    hide = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        done = subprocess.run(_command(start), capture_output=True, text=True, timeout=TIMEOUT_S,
                              stdin=subprocess.DEVNULL, **hide)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DataError("The folder window could not be opened.",
                        "Type the path or click through the folders below instead.") from exc
    path = done.stdout.strip()
    if done.returncode != 0 or not path:
        if "-128" in done.stderr or done.returncode in (0, 1):   # cancelled (macOS: -128; zenity: 1)
            return None
        raise DataError("The folder window could not be opened.",
                        "Type the path or click through the folders below instead.")
    return path.rstrip("/\\") or path
