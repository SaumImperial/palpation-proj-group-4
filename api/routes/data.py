"""Choosing and loading the data folder: browse folders, open one, switch version, the shaded model surface."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel

from .. import config, folder_dialog, payloads
from ..data import io
from ..errors import DataError
from .common import store_of

router = APIRouter()


class OpenFolder(BaseModel):
    path: str | None = None          # None = the default data folder (data/ in the repo)
    version: str = config.DEFAULT_VERSION


@router.get("/status")
def status(request: Request):
    store = store_of(request)
    folder = config.DATA_DIR
    # False on a first start of the desktop app (no data folder chosen yet): the app asks for one
    has_data = folder.is_dir() and (bool(io.available_versions(folder))
                                    or any(io.subject_id(p.name) for p in folder.glob("*.csv")))
    return {"loaded": store.dataset is not None, "version": store.version,
            "defaultFolder": str(folder), "defaultHasData": has_data}


@router.get("/folders")
def list_folders(path: str | None = None):
    """Sub-folders of one folder on the server, for the "Data folder" picker. Starts at data/ in the repo."""
    folder = Path(path).expanduser() if path else config.DATA_DIR
    if not folder.is_dir():
        raise DataError(f"The folder '{folder}' could not be found.", "Pick another folder.")
    try:
        subs = sorted((p for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")),
                      key=lambda p: p.name.lower())
    except PermissionError as exc:
        raise DataError(f"The folder '{folder}' cannot be opened.", "Pick another folder.") from exc
    return {
        "path": str(folder.resolve()),
        "parent": str(folder.resolve().parent) if folder.resolve().parent != folder.resolve() else None,
        "versions": io.available_versions(folder),
        "csvCount": sum(1 for p in folder.glob("*.csv") if io.subject_id(p.name)),
        "folders": [{"name": p.name, "path": str(p.resolve())} for p in subs],
    }


@router.post("/folders/choose")
def choose_folder(path: str | None = None):
    """Open the computer's own folder window (Finder, Explorer) at `path`; {"path": null} if cancelled."""
    start = Path(path).expanduser() if path else config.DATA_DIR
    if not start.is_dir():
        start = config.DATA_DIR if config.DATA_DIR.is_dir() else Path.home()
    return {"path": folder_dialog.choose_folder(str(start.resolve()))}


@router.post("/dataset/open")
def open_folder(request: Request, body: OpenFolder):
    """Load one version of a data folder (the default is data/ in the repo)."""
    store = store_of(request)
    store.open(Path(body.path).expanduser() if body.path else config.DATA_DIR, body.version)
    return payloads.dataset(store)


@router.post("/dataset/version")
def change_version(request: Request, version: str):
    """Reload whatever folder is open, in another version."""
    store = store_of(request)
    # A picker can point at a version subfolder. Resolve its siblings from the study root.
    path = store.path or config.DATA_DIR
    if path.is_dir() and store.dataset is not None:
        path = store.dataset.folder
    store.open(path, version)
    return payloads.dataset(store)


@router.get("/dataset")
def get_dataset(request: Request):
    return payloads.dataset(store_of(request))


@router.get("/surface")
def get_surface(request: Request):
    return payloads.surface(store_of(request))
