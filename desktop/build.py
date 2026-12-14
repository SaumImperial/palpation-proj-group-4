"""Build the desktop app: the front end as plain files, then one app with Python and everything inside.

Run from the repository root, in the build environment (see desktop/README.md):

    python desktop/build.py

On a Mac it makes desktop/dist/Palpation-Review-mac.dmg, on Windows desktop/dist/Palpation-Review-windows.zip.
Each system can only build its own app; GitHub Actions builds both (.github/workflows/desktop.yml).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DESKTOP = REPO / "desktop"
DIST = DESKTOP / "dist"
WORK = DESKTOP / "build"
APP_NAME = "Palpation Review"
FILE_NAME = "Palpation-Review"


def build_front_end() -> None:
    """next build with PALPATION_DESKTOP=1 writes the front end as plain files to out/."""
    npx = "npx.cmd" if sys.platform == "win32" else "npx"
    subprocess.run([npx, "next", "build"], cwd=REPO, check=True, env={**os.environ, "PALPATION_DESKTOP": "1"})


def build_app() -> None:
    """PyInstaller: Python, the backend, the front end and the login file in one app folder."""
    import PyInstaller.__main__

    def data(source: Path, target: str) -> str:
        return f"{source}{os.pathsep}{target}"

    PyInstaller.__main__.run([
        str(DESKTOP / "launcher.py"),
        "--name", APP_NAME,
        "--windowed", "--noconfirm", "--clean",
        "--distpath", str(DIST), "--workpath", str(WORK), "--specpath", str(WORK),
        "--paths", str(REPO),
        "--collect-submodules", "api",
        "--add-data", data(REPO / "out", "web"),
        "--add-data", data(REPO / "data" / "users.json", "data"),
        "--icon", str(DESKTOP / "icon.png"),
        "--osx-bundle-identifier", "org.palpationreview.app",
    ])


def package() -> Path:
    """One file to download: a disk image on a Mac, a zip on Windows."""
    if sys.platform == "darwin":
        out = DIST / f"{FILE_NAME}-mac.dmg"
        out.unlink(missing_ok=True)
        # staged outside the repo: the Applications link must not be inside it, or TypeScript reads /Applications
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            # ditto keeps the app's links and signature intact; the Applications link lets people drag it across
            subprocess.run(["ditto", str(DIST / f"{APP_NAME}.app"), str(stage / f"{APP_NAME}.app")], check=True)
            (stage / "Applications").symlink_to("/Applications")
            subprocess.run(["hdiutil", "create", "-volname", APP_NAME, "-srcfolder", str(stage),
                            "-format", "UDZO", "-ov", str(out)], check=True)
        return out
    if sys.platform == "win32":
        return Path(shutil.make_archive(str(DIST / f"{FILE_NAME}-windows"), "zip", DIST, APP_NAME))
    raise SystemExit("Only macOS and Windows builds are set up.")


def main() -> None:
    if not (REPO / "data" / "users.json").is_file():
        raise SystemExit("data/users.json is missing; the app needs it for sign-in.")
    build_front_end()
    build_app()
    print("Built", package())


if __name__ == "__main__":
    main()
