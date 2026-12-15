"""One examination: samples and measures, pressure-pad frames, jump-to moments, transcript, video, 3D model."""

from __future__ import annotations

import json

import numpy as np
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from .. import config, payloads
from ..data import io
from ..errors import DataError
from .common import store_of

router = APIRouter()
CHUNK = 1 << 20


class VideoChoice(BaseModel):
    file: str | None = None      # a file in the videos folder; None keeps the current clip
    offset: float = 0.0          # seconds added to recording time to get video time


def _ranged_file(path, range_header: str | None, media_type: str):
    """Serve a file, honouring a "Range: bytes=a-b" request (browsers need it to jump around in a video)."""
    size = path.stat().st_size
    start, end = 0, size - 1
    if range_header and range_header.startswith("bytes="):
        first = range_header[6:].split(",")[0].strip()
        a, _, b = first.partition("-")
        if a:
            start, end = int(a), int(b) if b else size - 1
        elif b:                                   # "bytes=-500" = the last 500 bytes
            start = max(size - int(b), 0)
        end = min(end, size - 1)
        if start > end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})

    def body():
        with path.open("rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(CHUNK, left))
                if not chunk:
                    break
                left -= len(chunk)
                yield chunk

    headers = {"Accept-Ranges": "bytes", "Content-Length": str(end - start + 1)}
    if range_header:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return StreamingResponse(body(), status_code=206 if range_header else 200, media_type=media_type, headers=headers)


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
    found = bool(entry) and io.video_path(store.videos_dir, entry["file"]) is not None
    return {"available": found, "offset": entry["offset"] if entry else 0.0, "file": entry["file"] if entry else None}


@router.get("/exams/{exam_id}/video")
def get_video(request: Request, exam_id: str):
    """Stream the examination's video (mapped in data/videos.csv, stored in data/videos/)."""
    store = store_of(request)
    entry = store.videos.get(exam_id)
    if not entry:
        raise DataError(f"'{exam_id}' has no video listed in {config.VIDEOS_FILE}.",
                        "See data/README.md for how to add the videos.")
    path = io.video_path(store.videos_dir, entry["file"])
    if path is None:
        raise DataError(f"The video '{entry['file']}' is not in the videos folder.",
                        "Download it and put it in data/videos/ (see data/README.md).")
    response = _ranged_file(path, request.headers.get("range"), config.VIDEO_TYPES[path.suffix.lower()])
    response.headers["Cache-Control"] = "private, no-store"
    return response


@router.put("/exams/{exam_id}/video")
def put_video(request: Request, exam_id: str, choice: VideoChoice):
    """Keep this examination's clip and time offset (written to data/videos.csv)."""
    store_of(request).set_video(exam_id, choice.file, choice.offset)
    return get_video_info(request, exam_id)


@router.get("/videos")
def list_videos(request: Request):
    """The clips in the videos folder, to choose one for an examination that has none."""
    store = store_of(request)
    store.require()
    return {"folder": str(store.videos_dir), "files": store.list_videos()}


@router.get("/exams/{exam_id}/model-offset")
def get_model_offset(request: Request, exam_id: str):
    """How far the 3D model sat from its usual place in this recording (mm), fitted to the firm presses."""
    return store_of(request).model_offset(exam_id)


@router.get("/model/mesh")
def get_mesh():
    """The breast model surface in the tracker frame, decimated for the browser (scripts/make_mesh.py)."""
    path = config.MODEL_DIR / config.MESH_FILE
    if not path.is_file():
        raise HTTPException(status_code=404,
                            detail="The 3D breast model is not set up. Run scripts/make_mesh.py (see data/README.md).")
    return {**json.loads(path.read_text()), "navel_mm": list(config.NAVEL)}
