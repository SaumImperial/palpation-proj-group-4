"""One examination: samples and measures, pressure-pad frames, jump-to moments, transcript, video, 3D model."""

from __future__ import annotations

import json

import numpy as np
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from .. import config, payloads
from ..errors import DataError
from .common import store_of

router = APIRouter()
VIDEO_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}


@router.get("/exams/{exam_id}")
def get_exam(request: Request, exam_id: str, trim: bool = False):
    store = store_of(request)
    return payloads.exam(store, store.data(exam_id, trim), trim)


@router.get("/exams/{exam_id}/pad")
def get_pad(request: Request, exam_id: str, trim: bool = False):
    """Pad frames as bytes: one per sensor, one frame per sample, rows then columns.

    Each value is the rise above resting, scaled so 255 = PAD_DISPLAY_MAX. That keeps the
    download small (about 2 KB per frame) and is all the picture needs."""
    pad = store_of(request).pad(exam_id, trim)
    scaled = np.clip(pad.frames / config.PAD_DISPLAY_MAX * 255, 0, 255).astype(np.uint8)
    return Response(scaled.tobytes(), media_type="application/octet-stream")


@router.get("/exams/{exam_id}/transcript")
def get_transcript(request: Request, exam_id: str, trim: bool = False):
    """What the examiner said (from data/events.csv), on the examination's own clock. Empty if there is none."""
    return payloads.clean(store_of(request).transcript(exam_id, trim))


@router.get("/exams/{exam_id}/events")
def get_events(request: Request, exam_id: str, trim: bool = False):
    """Teaching moments to jump to. time is null when it never happened."""
    store = store_of(request)
    d = store.data(exam_id, trim)
    geometry = store.dataset.geometry
    s = d.proc.samples
    on = s["contact"].to_numpy()
    first = float(s["t"].to_numpy()[on][0]) if on.any() else None
    events = [{"label": "First touch", "time": first}]
    events += [{"label": f"Start of {geometry.breasts[p.breast].label.lower()}", "time": p.t_start}
               for p in d.proc.phases]
    for lump in geometry.lumps:
        wait = d.metrics[f"lump{lump.lump_id}_first_s"]
        never = first is None or np.isnan(wait)
        events.append({"label": f"First contact with lump {lump.lump_id}", "time": None if never else first + wait})
    for e in store.transcript(exam_id, trim):
        events.append({"label": f"Said: {e['label'].lower()}" + (f" ({e['where']})" if e["where"] else ""),
                       "time": e["time"]})
    return payloads.clean(events)


@router.get("/exams/{exam_id}/video/info")
def get_video_info(request: Request, exam_id: str):
    """Whether this examination has a video in the videos folder, and its time offset."""
    store = store_of(request)
    store.require()
    entry = store.videos.get(exam_id)
    found = bool(entry) and (config.VIDEOS_DIR / entry["file"]).is_file()
    return {"available": found, "offset": entry["offset"] if entry else 0.0, "file": entry["file"] if entry else None}


@router.get("/exams/{exam_id}/video")
def get_video(request: Request, exam_id: str):
    """Stream the examination's video (mapped in data/videos.csv, stored in data/videos/)."""
    entry = store_of(request).videos.get(exam_id)
    if not entry:
        raise DataError(f"'{exam_id}' has no video listed in {config.VIDEOS_FILE}.",
                        "See data/README.md for how to add the videos.")
    path = config.VIDEOS_DIR / entry["file"]
    if not path.is_file():
        raise DataError(f"The video '{entry['file']}' is not in the videos folder.",
                        "Download it and put it in data/videos/ (see data/README.md).")
    return FileResponse(path, media_type=VIDEO_TYPES.get(path.suffix.lower(), "application/octet-stream"))


@router.get("/model/mesh")
def get_mesh():
    """The breast model surface in the tracker frame, decimated for the browser (scripts/make_mesh.py)."""
    path = config.MODEL_DIR / config.MESH_FILE
    if not path.is_file():
        raise HTTPException(status_code=404,
                            detail="The 3D breast model is not set up. Run scripts/make_mesh.py (see data/README.md).")
    return {**json.loads(path.read_text()), "navel_mm": list(config.NAVEL)}
