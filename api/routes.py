"""HTTP routes.

Fake mode (``FAKE_DATA=1``) answers from ``fake.py``. Real mode serves the
ingested sessions in ``data/processed`` through modules A and B. The summary
report needs module C and returns 501 in real mode until it exists.
"""

from __future__ import annotations

import base64
import json
import tempfile
from datetime import date
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse

from . import config
from .data.models import NAVEL_MM, LayoutV1
from . import analysis
from .data import io as data_io
from . import processing as baseline
from . import auth, fake, ml, patterns, schemas, store

public = APIRouter()
router = APIRouter(dependencies=[Depends(auth.require_user)])

PRESSURE_UNITS = "N"
PAD_UNITS = "pad units"


def _fake() -> bool:
    return config.fake_mode_enabled()


def _check_fake_id(session_id: str) -> None:
    if session_id not in fake.fake_ids():
        raise HTTPException(status_code=404, detail=f"unknown session {session_id!r}")


def _summary_from_entry(entry: dict) -> schemas.SessionSummary:
    ingested = entry["ingested"]
    return schemas.SessionSummary(
        id=entry["session_id"],
        participant=schemas.ParticipantOut(id=entry["participant_id"], role=entry["role"], experience_level=entry["experience_level"]),
        date=entry["date"],
        sample_rate_hz=entry.get("sample_rate_hz", 1.0) if ingested else 1.0,
        n_frames=entry.get("n_frames", 0) if ingested else 0,
        n_sensors=entry.get("n_sensors", 0) if ingested else 0,
        duration_s=entry.get("duration_s", 0.0) if ingested else 0.0,
        has_pressure_pad=bool(entry.get("n_sensors", 0)) if ingested else False,
        has_finger_tracking=ingested,
    )


@public.get("/health", response_model=schemas.HealthResponse)
def health() -> schemas.HealthResponse:
    return schemas.HealthResponse(status="ok", fake_data=_fake(), auth_required=auth.auth_required())


@public.post("/auth/login", response_model=schemas.MeResponse)
def login(body: schemas.LoginRequest, response: Response) -> schemas.MeResponse:
    if not auth.auth_required():
        return schemas.MeResponse(username="anonymous", auth_required=False)
    if not auth.verify_password(body.username, body.password):
        raise HTTPException(status_code=401, detail="wrong username or password")
    auth.set_session_cookie(response, body.username)
    return schemas.MeResponse(username=body.username, auth_required=True)


@public.post("/auth/logout", status_code=204)
def logout(response: Response) -> Response:
    auth.clear_session_cookie(response)
    response.status_code = 204
    return response


@public.get("/auth/me", response_model=schemas.MeResponse)
def me(user: str | None = Depends(auth.current_user)) -> schemas.MeResponse:
    if user is None:
        raise HTTPException(status_code=401, detail="login required")
    return schemas.MeResponse(username=user, auth_required=auth.auth_required())


@router.get("/config/pressure_bands", response_model=schemas.PressureBandsResponse)
def get_pressure_bands() -> schemas.PressureBandsResponse:
    """Light / medium / deep finger-force bands (same in fake and real mode)."""
    return schemas.PressureBandsResponse(
        bands=[schemas.PressureBand(band=b, low=lo, high=hi) for b, lo, hi in baseline.PRESSURE_BANDS_N], provisional=True
    )


@router.get("/sessions", response_model=schemas.SessionList)
def list_sessions() -> schemas.SessionList:
    if _fake():
        return fake.session_list()
    items = [_summary_from_entry(e) for e in store.list_sessions()]
    return schemas.SessionList(sessions=items, total=len(items))


@router.get("/sessions/{session_id}", response_model=schemas.SessionDetail)
def get_session(session_id: str) -> schemas.SessionDetail:
    if _fake():
        _check_fake_id(session_id)
        return fake.detail(session_id)
    entry = store.session_entry(session_id)
    return schemas.SessionDetail(
        **_summary_from_entry(entry).model_dump(),
        lumps=[],  # data/lumps.csv not provided by the lab yet
        source_file=entry["raw_file"],
        notes=entry.get("notes") or None,
        ingested=entry["ingested"],
        video_file=entry.get("video_file") or None,
        video_offset_s=float(entry.get("video_offset_s") or 0.0),
        video_available=bool(entry.get("video_file")) and (config.videos_dir() / Path(entry["video_file"]).name).is_file(),
    )


@router.post("/sessions", response_model=schemas.SessionCreateResponse, status_code=201)
async def create_session(
    file: UploadFile = File(..., description="raw recording (CSV)"),
    participant_id: str = Form(...),
    role: str = Form(...),
    experience_level: str = Form(...),
    date: date = Form(...),
    notes: str | None = Form(None),
) -> schemas.SessionCreateResponse:
    filename = Path(file.filename or "upload.csv").name
    n_bytes = 0
    if _fake():
        while chunk := await file.read(1 << 20):
            n_bytes += len(chunk)
        return fake.create(filename, n_bytes, participant_id)

    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="only .csv recordings are accepted")
    with tempfile.NamedTemporaryFile("wb", suffix=".csv", delete=False) as tmp:
        while chunk := await file.read(1 << 20):
            tmp.write(chunk)
            n_bytes += len(chunk)
        tmp_path = Path(tmp.name)
    try:
        session = store.add_upload(tmp_path, filename, participant_id, role, experience_level, date, notes)
    finally:
        tmp_path.unlink(missing_ok=True)
    return schemas.SessionCreateResponse(
        id=session.id, filename=filename, n_bytes=n_bytes, status="ingested", message=f"stored as data/raw/{filename} and cached"
    )


_VIDEO_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}


@router.get("/videos", response_model=schemas.VideoListResponse)
def list_videos() -> schemas.VideoListResponse:
    """Clips under data/videos (gitignored) that can be assigned to sessions."""
    if _fake():
        return schemas.VideoListResponse(videos=[])
    return schemas.VideoListResponse(videos=[schemas.VideoFile(**v) for v in store.list_videos()])


@router.put("/sessions/{session_id}/video", response_model=schemas.SessionDetail)
def assign_video(session_id: str, body: schemas.VideoAssignRequest) -> schemas.SessionDetail:
    """Map a clip (and its time offset) to a session; persisted in metadata.csv."""
    if _fake():
        _check_fake_id(session_id)
        raise HTTPException(status_code=501, detail="videos cannot be assigned in fake mode")
    store.session_entry(session_id)
    store.set_video(session_id, body.video_file, body.video_offset_s)
    return get_session(session_id)


@router.get("/sessions/{session_id}/video")
def get_video(session_id: str) -> FileResponse:
    """Stream the session's video (mapped in metadata.csv, stored under data/videos)."""
    if _fake():
        _check_fake_id(session_id)
        raise HTTPException(status_code=404, detail="no videos in fake mode")
    entry = store.session_entry(session_id)
    name = entry.get("video_file")
    if not name:
        raise HTTPException(status_code=404, detail=f"session {session_id} has no video mapped (metadata.csv video_file)")
    path = config.videos_dir() / Path(name).name
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"video {path.name} not found under data/videos")
    return FileResponse(path, media_type=_VIDEO_TYPES.get(path.suffix.lower(), "application/octet-stream"), filename=path.name)


@router.get("/sessions/{session_id}/heatmap", response_model=schemas.HeatmapResponse)
def get_heatmap(
    session_id: str,
    kind: Literal["coverage", "mean_pressure", "peak_pressure"] = "coverage",
) -> schemas.HeatmapResponse:
    if _fake():
        _check_fake_id(session_id)
        return fake.heatmap(session_id, kind)
    session = store.load_session(session_id)
    if session.readings is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} has no pressure pad data")
    if kind == "coverage":
        values, units = baseline.coverage(session), "fraction"
    else:
        mean, peak = baseline.pressure_map(session)
        values, units = (mean if kind == "mean_pressure" else peak), PAD_UNITS
    grid = values.reshape(LayoutV1.N_ROWS, LayoutV1.N_COLS)
    return schemas.HeatmapResponse(
        session_id=session_id, kind=kind, n_rows=LayoutV1.N_ROWS, n_cols=LayoutV1.N_COLS,
        values=np.round(grid, 6).tolist(), units=units,
    )


@router.get("/sessions/{session_id}/pressure", response_model=schemas.PressureSeriesResponse)
def get_pressure_series(
    session_id: str,
    source: Literal["pad_total", "finger_force_left", "finger_force_right"] = "pad_total",
) -> schemas.PressureSeriesResponse:
    if _fake():
        _check_fake_id(session_id)
        return fake.pressure_series(session_id, source)
    session = store.load_session(session_id)
    if source == "pad_total":
        if session.readings is None:
            raise HTTPException(status_code=404, detail=f"session {session_id} has no pressure pad data")
        values, units = baseline.pad_total(session), PAD_UNITS
    else:
        values, units = baseline.finger_force(session, 0 if source.endswith("left") else 1), PRESSURE_UNITS
    t = session.timestamps - session.timestamps[0]
    return schemas.PressureSeriesResponse(
        session_id=session_id, source=source,
        timestamps_s=np.round(t, 4).tolist(), pressure=np.round(values, 5).tolist(), units=units,
    )


@router.get("/sessions/{session_id}/path", response_model=schemas.FingerPathResponse)
def get_finger_path(session_id: str, finger: Literal["left", "right"] = "right") -> schemas.FingerPathResponse:
    if _fake():
        _check_fake_id(session_id)
        return fake.finger_path(session_id, finger)
    session = store.load_session(session_id)
    if session.finger_positions is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} has no finger tracking")
    f = 0 if finger == "left" else 1
    pos, n_invalid = baseline.clean_positions(session, f)
    t = session.timestamps - session.timestamps[0]
    vertices, region, top = _model_arrays(session_id)
    under: list[int] = []
    if vertices is not None and top is not None:
        forces2 = np.stack([baseline.finger_force(session, k) for k in range(2)], axis=1)
        positions2 = np.stack([baseline.clean_positions(session, k)[0] for k in range(2)], axis=1)
        under = analysis.under_mound_mask(positions2, forces2, vertices, top, region)[:, f].astype(int).tolist()
    return schemas.FingerPathResponse(
        session_id=session_id, finger=finger,
        timestamps_s=np.round(t, 4).tolist(),
        x_mm=np.round(pos[:, 0], 2).tolist(), y_mm=np.round(pos[:, 1], 2).tolist(), z_mm=np.round(pos[:, 2], 2).tolist(),
        force_n=np.round(baseline.finger_force(session, f), 4).tolist(),
        navel_mm=NAVEL_MM,
        model_offset_mm=store.model_offset(session_id),
        pressure_bands=[schemas.PressureBand(band=b, low=lo, high=hi) for b, lo, hi in baseline.PRESSURE_BANDS_N],
        n_invalid_frames=n_invalid,
        under_mound=under,
    )


@router.get("/sessions/{session_id}/sites", response_model=schemas.SitesResponse)
def get_sites(session_id: str, finger: Literal["left", "right", "both"] = "both") -> schemas.SitesResponse:
    """Palpation sites in time order: the examiner's search pattern."""
    if _fake():
        _check_fake_id(session_id)
        return fake.sites(session_id, finger)
    session = store.load_session(session_id)
    if session.finger_positions is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} has no finger tracking")
    fingers = ("left", "right") if finger == "both" else (finger,)
    sites = []
    for name in fingers:
        for s in baseline.palpation_sites(session, 0 if name == "left" else 1):
            sites.append(schemas.PalpationSite(finger=name, **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()}))
    sites.sort(key=lambda s: s.t_start)
    sites = [s.model_copy(update={"index": k + 1}) for k, s in enumerate(sites)]
    duration = session.duration_s or 1.0
    return schemas.SitesResponse(
        session_id=session_id, finger=finger, sites=sites, n_sites=len(sites),
        mean_dwell_s=round(float(np.mean([s.duration_s for s in sites])) if sites else 0.0, 3),
        sites_per_min=round(60.0 * len(sites) / duration, 2),
    )


@router.get("/sessions/{session_id}/pad_frames", response_model=schemas.PadFramesResponse)
def get_pad_frames(session_id: str, max_frames: int = Query(600, ge=10, le=5000)) -> schemas.PadFramesResponse:
    """Downsampled pad frames (rise above resting level, bytes) for animation."""
    if _fake():
        _check_fake_id(session_id)
        return fake.pad_frames(session_id, max_frames)
    session = store.load_session(session_id)
    if session.readings is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} has no pressure pad data")
    rise = baseline.pressure_rise(session)
    step = max(1, -(-session.n_frames // max_frames))
    idx = np.arange(0, session.n_frames, step)
    sub = rise[idx]
    vmax = float(np.percentile(sub, 99.5)) if sub.size else 0.0
    if vmax <= 0:
        vmax = float(sub.max()) if sub.size and sub.max() > 0 else 1.0
    frames = np.round(255 * np.clip(sub / vmax, 0, 1)).astype(np.uint8)
    t = session.timestamps[idx] - session.timestamps[0]
    return schemas.PadFramesResponse(
        session_id=session_id,
        n_rows=LayoutV1.N_ROWS,
        n_cols=LayoutV1.N_COLS,
        timestamps_s=np.round(t, 4).tolist(),
        vmax=round(vmax, 6),
        units=PAD_UNITS,
        frames_b64=base64.b64encode(frames.tobytes()).decode("ascii"),
    )


@router.get("/model/mesh", response_model=schemas.MeshResponse)
def get_model_mesh() -> schemas.MeshResponse:
    """The breast model surface in the tracker frame, decimated for the browser."""
    if _fake():
        return fake.mesh()
    path = config.model_mesh_json()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="breast model not available; run scripts/make_mesh.py on the lab's OBJ file")
    payload = json.loads(path.read_text())
    return schemas.MeshResponse(**payload, navel_mm=NAVEL_MM)


def _model_arrays(session_id: str) -> tuple[np.ndarray | None, np.ndarray | None, np.ndarray | None]:
    """Model vertices (shifted by the session's fitted offset), breast-region and top-surface flags, or Nones."""
    mesh_path = config.model_mesh_json()
    if not mesh_path.is_file():
        return None, None, None
    payload = json.loads(mesh_path.read_text())
    if not payload.get("breast_region"):
        return None, None, None
    offset = np.asarray(store.model_offset(session_id) or (0.0, 0.0, 0.0))
    top = np.asarray(payload["top_surface"], dtype=bool) if payload.get("top_surface") else None
    return np.asarray(payload["vertices"], dtype=float) + offset, np.asarray(payload["breast_region"], dtype=bool), top


def _tracking_arrays(session_id: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[dict], dict | None, np.ndarray]:
    """Timestamps, cleaned positions ``[n, 2, 3]``, forces ``[n, 2]``, sites, breast centres and the under-mound mask of a real session."""
    session = store.load_session(session_id)
    if session.finger_positions is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} has no finger tracking")
    forces = np.stack([baseline.finger_force(session, f) for f in range(2)], axis=1)
    positions = np.stack([baseline.clean_positions(session, f)[0] for f in range(2)], axis=1)
    sites = sorted((dict(x, finger="left" if f == 0 else "right") for f in (0, 1) for x in baseline.palpation_sites(session, f)), key=lambda d: d["t_start"])
    vertices, region, top = _model_arrays(session_id)
    centres = analysis.breast_centres(vertices, region)
    under = analysis.under_mound_mask(positions, forces, vertices, top, region, centres)
    return session.timestamps, positions, forces, sites, centres, under


def _real_report(session_id: str) -> dict:
    session = store.load_session(session_id)
    if session.finger_positions is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} has no finger tracking")
    forces = np.stack([baseline.finger_force(session, f) for f in range(2)], axis=1)
    mesh_vertices, breast_region, top_surface = _model_arrays(session_id)
    positions = np.stack([baseline.clean_positions(session, f)[0] for f in range(2)], axis=1)
    return analysis.session_report(
        session_id,
        timestamps=session.timestamps,
        positions=positions,
        forces=forces,
        mesh_vertices=mesh_vertices,
        breast_region=breast_region,
        lumps=data_io.load_lumps(config.lumps_csv()),
        top_surface=top_surface,
    )


def _real_sites_summary(session_id: str) -> dict:
    session = store.load_session(session_id)
    sites = [s for f in (0, 1) for s in baseline.palpation_sites(session, f)]
    duration = session.duration_s or 1.0
    return {
        "n_sites": len(sites),
        "sites_per_min": 60.0 * len(sites) / duration,
        "mean_dwell_s": float(np.mean([s["duration_s"] for s in sites])) if sites else 0.0,
    }


def _real_feature_row(entry: dict) -> dict:
    sid = entry["session_id"]
    meta = {
        "participant_id": entry["participant_id"],
        "role": entry["role"],
        "experience_level": entry["experience_level"],
        "has_pressure_pad": bool(entry.get("n_sensors", 0)),
    }
    return analysis.session_features(_real_report(sid), _real_sites_summary(sid), meta)


@router.get("/analysis/features", response_model=schemas.FeaturesResponse)
def get_features() -> schemas.FeaturesResponse:
    """Per-session feature table (module C) for every ingested session."""
    if _fake():
        return fake.features_response()
    rows = store.features_table(_real_feature_row)
    notes = ["estimates as in each session's report notes"]
    if rows and all(r["role"] == "unknown" for r in rows):
        notes.append("role and experience level are 'unknown' until data/metadata.csv is filled in")
    return schemas.FeaturesResponse(features=[schemas.SessionFeatures(**r) for r in rows], n=len(rows), feature_names=list(analysis.FEATURE_NAMES), notes=notes)


@router.get("/analysis/groups", response_model=schemas.GroupsResponse)
def get_groups(by: Literal["role", "experience_level", "has_pressure_pad"] = "experience_level") -> schemas.GroupsResponse:
    """Mean and standard deviation of every feature per group."""
    if _fake():
        return fake.groups_response(by)
    rows = store.features_table(_real_feature_row)
    return schemas.GroupsResponse(by=by, groups=[schemas.GroupStat(**g) for g in analysis.group_stats(rows, by)], feature_names=list(analysis.FEATURE_NAMES))


@router.get("/sessions/{session_id}/report", response_model=schemas.SummaryReport)
def get_report(session_id: str) -> schemas.SummaryReport:
    if _fake():
        _check_fake_id(session_id)
        return fake.report(session_id)
    return schemas.SummaryReport(**_real_report(session_id))


@router.get("/sessions/{session_id}/patterns", response_model=schemas.PatternsResponse)
def get_patterns(session_id: str) -> schemas.PatternsResponse:
    """Search-pattern analysis: regions visited, directions, episodes and phases (module C)."""
    if _fake():
        _check_fake_id(session_id)
        return fake.patterns_response(session_id)
    t, positions, forces, sites, centres, under = _tracking_arrays(session_id)
    return schemas.PatternsResponse(session_id=session_id, **patterns.analyse(timestamps=t, positions=positions, forces=forces, sites=sites, centres=centres, under=under))


@router.get("/sessions/{session_id}/path_images", response_model=schemas.PathImagesResponse)
def get_path_images(session_id: str, size: int = Query(patterns.IMAGE_SIZE, ge=16, le=256)) -> schemas.PathImagesResponse:
    """The examination's trajectory as three orthographic images at a fixed scale (module C)."""
    if _fake():
        _check_fake_id(session_id)
        return fake.path_images_response(session_id, size)
    t, positions, forces, _sites, centres, _under = _tracking_arrays(session_id)
    images, source = patterns.trajectory_images(positions, forces, t, centres, size)
    return schemas.PathImagesResponse(
        session_id=session_id, source=source, size=size,
        views={k: patterns.png_b64(v) for k, v in images.items()},
        bounds_mm={k: [list(a) for a in v] for k, v in patterns.VIEW_BOUNDS.items()},
    )


def warm_up() -> None:
    """Compute the slow cross-session analysis in the background at start-up (real mode only)."""
    if _fake():
        return
    try:
        store.cached("similarity", _real_similarity, persist=True)
    except Exception:  # noqa: BLE001 - a missing data dir is fine at start-up
        pass


def _real_similarity() -> dict:
    inputs = []
    for e in store.list_sessions():
        if not e["ingested"]:
            continue
        sid = e["session_id"]
        t, positions, forces, sites, centres, under = _tracking_arrays(sid)
        pat = patterns.analyse(timestamps=t, positions=positions, forces=forces, sites=sites, centres=centres, under=under)
        inputs.append({"session_id": sid, "timestamps": t, "positions": positions, "forces": forces, "centres": centres, "region_string": pat["region_string"]})
    return ml.analyse_sessions(inputs)


@router.get("/analysis/similarity", response_model=schemas.SimilarityResponse)
def get_similarity() -> schemas.SimilarityResponse:
    """Motion motifs (windows -> images -> autoencoder -> k-means) and four session-to-session distances (module C)."""
    if _fake():
        return fake.similarity_response()
    return schemas.SimilarityResponse(**store.cached("similarity", _real_similarity, persist=True))
