"""Deterministic fake data for ``FAKE_DATA=1``.

Fourteen sessions with ids ``FAKE-001`` .. ``FAKE-014``. Every array is seeded
from the session id, so the same id always returns the same numbers and tests
can assert on shapes without flakiness. Nothing here touches ``data/``.
"""

from __future__ import annotations

import base64
import zlib
from datetime import date, timedelta

import numpy as np

from .data.models import NAVEL_MM, LayoutV1
from .analysis import FEATURE_NAMES, group_stats, pressure_summary, session_features
from .processing import PRESSURE_BANDS_N, pressure_band
from .schemas import (
    PRESSURE_BANDS,
    QUADRANTS,
    FingerPathResponse,
    HeatmapResponse,
    MeshAlignment,
    MeshResponse,
    PadFramesResponse,
    PressureBand,
    PalpationSite,
    FeaturesResponse,
    GroupsResponse,
    GroupStat,
    SessionFeatures,
    SitesResponse,
    LumpContact,
    LumpOut,
    ParticipantOut,
    PressureBandTime,
    PressureSeriesResponse,
    SessionCreateResponse,
    SessionDetail,
    SessionList,
    SessionSummary,
    SummaryReport,
)

N_FAKE_SESSIONS = 14
SAMPLE_RATE_HZ = 12.0
PRESSURE_UNITS = "N"

_ROLES = ("student", "clinician")
_LEVELS = ("novice", "intermediate", "expert")

FAKE_LUMPS = [
    LumpOut(id="L1", position=(160.0, 80.0, 40.0), radius=8.0),
    LumpOut(id="L2", position=(210.0, 95.0, -10.0), radius=6.0),
    LumpOut(id="L3", position=(190.0, 70.0, 20.0), radius=10.0),
]


def fake_ids() -> list[str]:
    return [f"FAKE-{i:03d}" for i in range(1, N_FAKE_SESSIONS + 1)]


def _rng(session_id: str, salt: str = "") -> np.random.Generator:
    """Generator seeded from a stable digest of (session_id, salt)."""
    seed = zlib.crc32(f"{session_id}|{salt}".encode())
    return np.random.default_rng(seed)


def _n_frames(session_id: str) -> int:
    return int(_rng(session_id, "frames").integers(1_000, 3_600))


def summary(session_id: str) -> SessionSummary:
    i = int(session_id.split("-")[-1])
    rng = _rng(session_id, "summary")
    n_frames = _n_frames(session_id)
    has_pad = i > 7  # mirrors the real set: earlier recordings have no pad
    return SessionSummary(
        id=session_id,
        participant=ParticipantOut(
            id=f"P{i:02d}",
            role=_ROLES[int(rng.integers(0, len(_ROLES)))],
            experience_level=_LEVELS[int(rng.integers(0, len(_LEVELS)))],
        ),
        date=date(2021, 9, 8) + timedelta(days=i // 5),
        sample_rate_hz=SAMPLE_RATE_HZ,
        n_frames=n_frames,
        n_sensors=LayoutV1.N_ROWS * LayoutV1.N_COLS if has_pad else 0,
        duration_s=round((n_frames - 1) / SAMPLE_RATE_HZ, 3),
        has_pressure_pad=has_pad,
        has_finger_tracking=True,
    )


def session_list() -> SessionList:
    items = [summary(sid) for sid in fake_ids()]
    return SessionList(sessions=items, total=len(items))


def detail(session_id: str) -> SessionDetail:
    s = summary(session_id)
    return SessionDetail(
        **s.model_dump(),
        lumps=FAKE_LUMPS,
        source_file=f"data/raw/{session_id}.csv",
        notes="synthetic session served by FAKE_DATA=1",
        ingested=True,
    )


def create(filename: str, n_bytes: int, participant_id: str) -> SessionCreateResponse:
    return SessionCreateResponse(
        id=f"FAKE-UPLOAD-{participant_id}",
        filename=filename,
        n_bytes=n_bytes,
        status="accepted",
        message="fake mode: file discarded, nothing written to data/",
    )


def _blobs(rng: np.random.Generator, n_rows: int, n_cols: int, k: int) -> np.ndarray:
    """Sum of k Gaussian bumps on an n_rows x n_cols grid, scaled to [0, 1]."""
    yy, xx = np.mgrid[0:n_rows, 0:n_cols]
    out = np.zeros((n_rows, n_cols))
    for _ in range(k):
        cy, cx = rng.uniform(0, n_rows), rng.uniform(0, n_cols)
        sy, sx = rng.uniform(3, 8), rng.uniform(3, 8)
        out += rng.uniform(0.3, 1.0) * np.exp(-(((yy - cy) / sy) ** 2 + ((xx - cx) / sx) ** 2) / 2)
    return out / out.max()


def heatmap(session_id: str, kind: str) -> HeatmapResponse:
    rng = _rng(session_id, f"heatmap:{kind}")
    n_rows, n_cols = LayoutV1.N_ROWS, LayoutV1.N_COLS
    values = _blobs(rng, n_rows, n_cols, k=int(rng.integers(4, 9)))
    if kind == "coverage":
        units = "fraction"
    else:
        scale = 3.0 if kind == "mean_pressure" else 9.0
        values = values * scale
        units = PRESSURE_UNITS
    return HeatmapResponse(
        session_id=session_id,
        kind=kind,  # type: ignore[arg-type]
        n_rows=n_rows,
        n_cols=n_cols,
        values=np.round(values, 4).tolist(),
        units=units,
    )


def pressure_series(session_id: str, source: str) -> PressureSeriesResponse:
    rng = _rng(session_id, f"pressure:{source}")
    n = _n_frames(session_id)
    t = np.arange(n) / SAMPLE_RATE_HZ
    p = np.zeros(n)
    for _ in range(int(rng.integers(15, 40))):  # palpation presses
        c, w, a = rng.uniform(0, t[-1]), rng.uniform(0.4, 1.5), rng.uniform(1.0, 8.0)
        p += a * np.exp(-(((t - c) / w) ** 2) / 2)
    p += rng.normal(0, 0.05, n)
    p = np.clip(p, 0, None)
    return PressureSeriesResponse(
        session_id=session_id,
        source=source,  # type: ignore[arg-type]
        timestamps_s=np.round(t, 4).tolist(),
        pressure=np.round(p, 4).tolist(),
        units=PRESSURE_UNITS,
    )


def finger_path(session_id: str, finger: str) -> FingerPathResponse:
    """Smooth random walk over the model's top view with occasional presses."""
    rng = _rng(session_id, f"path:{finger}")
    n = _n_frames(session_id)
    t = np.arange(n) / SAMPLE_RATE_HZ
    steps = rng.normal(0, 1.0, (n, 3)).cumsum(axis=0)
    kernel = np.ones(25) / 25
    smooth = np.stack([np.convolve(steps[:, k], kernel, mode="same") for k in range(3)], axis=1)
    smooth -= smooth.mean(axis=0)
    scale = np.array([60.0, 25.0, 120.0])  # x (inferior), y (height), z (lateral)
    centre = np.array([0.0, 120.0, 0.0])
    pos = centre + smooth / (np.abs(smooth).max(axis=0) + 1e-9) * scale
    force = np.zeros(n)
    for _ in range(int(rng.integers(15, 40))):
        c, w, a = rng.uniform(0, t[-1]), rng.uniform(0.4, 1.5), rng.uniform(0.5, 4.5)
        force += a * np.exp(-(((t - c) / w) ** 2) / 2)
    pos[:, 1] -= 20.0 * np.clip(force / (force.max() + 1e-9), 0, 1)  # finger dips when pressing
    return FingerPathResponse(
        session_id=session_id,
        finger=finger,  # type: ignore[arg-type]
        timestamps_s=np.round(t, 4).tolist(),
        x_mm=np.round(pos[:, 0], 2).tolist(),
        y_mm=np.round(pos[:, 1], 2).tolist(),
        z_mm=np.round(pos[:, 2], 2).tolist(),
        force_n=np.round(force, 4).tolist(),
        navel_mm=NAVEL_MM,
        pressure_bands=[PressureBand(band=b, low=lo, high=hi) for b, lo, hi in PRESSURE_BANDS_N],
    )


def mesh() -> MeshResponse:
    """A smooth torso-like surface with two bumps, on a 36 x 40 grid (tracker frame)."""
    xs = np.linspace(-120, 220, 36)  # head to feet
    zs = np.linspace(-230, 230, 40)  # across the body
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    Y = 25 + 90 * np.exp(-(((X - 0) / 70) ** 2 + ((np.abs(Z) - 110) / 60) ** 2)) + 10 * np.cos(Z / 160)
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    n_z = len(zs)
    faces = []
    for i in range(len(xs) - 1):
        for j in range(n_z - 1):
            a, b, c, d = i * n_z + j, i * n_z + j + 1, (i + 1) * n_z + j, (i + 1) * n_z + j + 1
            faces += [(a, b, c), (b, d, c)]
    return MeshResponse(
        frame="trakSTAR_mm",
        source="synthetic (FAKE_DATA=1)",
        alignment=MeshAlignment(method="synthetic surface, no alignment", median_residual_mm=0.0, p90_residual_mm=0.0, estimated=True),
        n_vertices=len(verts),
        n_faces=len(faces),
        vertices=[tuple(np.round(v, 1)) for v in verts],
        faces=faces,
        navel_mm=NAVEL_MM,
        top_surface=[1] * len(verts),
        breast_region=[int(v[1] > 70) for v in verts],
    )


def pad_frames(session_id: str, max_frames: int) -> PadFramesResponse:
    """A pressing spot that wanders over the grid, with a soft bump at each press."""
    rng = _rng(session_id, "pad_frames")
    n_rows, n_cols = LayoutV1.N_ROWS, LayoutV1.N_COLS
    n = _n_frames(session_id)
    step = max(1, -(-n // max_frames))
    idx = np.arange(0, n, step)
    t = idx / SAMPLE_RATE_HZ
    yy, xx = np.mgrid[0:n_rows, 0:n_cols]
    cy = n_rows / 2 + (n_rows / 3) * np.sin(t / 9.0)
    cx = n_cols / 2 + (n_cols / 2.6) * np.cos(t / 13.0)
    amp = np.clip(np.sin(t / 1.3) ** 6 + 0.2 * rng.normal(0, 0.05, t.size), 0, 1)
    frames = np.empty((t.size, n_rows * n_cols), dtype=np.uint8)
    for k in range(t.size):
        bump = amp[k] * np.exp(-(((yy - cy[k]) / 3.0) ** 2 + ((xx - cx[k]) / 3.5) ** 2) / 2)
        frames[k] = np.round(255 * np.clip(bump, 0, 1)).astype(np.uint8).ravel()
    return PadFramesResponse(
        session_id=session_id,
        n_rows=n_rows,
        n_cols=n_cols,
        timestamps_s=np.round(t, 4).tolist(),
        vmax=1.0,
        units="pad units",
        frames_b64=base64.b64encode(frames.tobytes()).decode("ascii"),
    )


def _sites_for(session_id: str, finger: str) -> list[PalpationSite]:
    """Sites from the fake path: contiguous presses, force-weighted centroids."""
    d = finger_path(session_id, finger)
    t = np.asarray(d.timestamps_s)
    f = np.asarray(d.force_n)
    pos = np.stack([d.x_mm, d.y_mm, d.z_mm], axis=1)
    contact = f >= PRESSURE_BANDS_N[0][1]
    out: list[PalpationSite] = []
    i = 0
    while i < len(f):
        if not contact[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(f) and contact[j + 1]:
            j += 1
        w = f[i : j + 1]
        c = (pos[i : j + 1] * w[:, None]).sum(axis=0) / w.sum()
        out.append(
            PalpationSite(
                index=len(out) + 1, finger=finger, t_start=float(t[i]), t_end=float(t[j]), duration_s=float(t[j] - t[i]),
                x_mm=round(float(c[0]), 2), y_mm=round(float(c[1]), 2), z_mm=round(float(c[2]), 2),
                peak_force_n=round(float(w.max()), 3), mean_force_n=round(float(w.mean()), 3), band=pressure_band(float(w.max())),
            )
        )
        i = j + 1
    return out


def sites(session_id: str, finger: str) -> SitesResponse:
    fingers = ("left", "right") if finger == "both" else (finger,)
    all_sites = sorted((s for fg in fingers for s in _sites_for(session_id, fg)), key=lambda s: s.t_start)
    all_sites = [s.model_copy(update={"index": k + 1}) for k, s in enumerate(all_sites)]
    duration = summary(session_id).duration_s or 1.0
    return SitesResponse(
        session_id=session_id, finger=finger, sites=all_sites, n_sites=len(all_sites),
        mean_dwell_s=round(float(np.mean([s.duration_s for s in all_sites])) if all_sites else 0.0, 3),
        sites_per_min=round(60.0 * len(all_sites) / duration, 2),
    )


def features() -> list[dict]:
    rows = []
    for sid in fake_ids():
        s = summary(sid)
        rep = report(sid).model_dump()
        st = sites(sid, "both")
        meta = {"participant_id": s.participant.id, "role": s.participant.role, "experience_level": s.participant.experience_level, "has_pressure_pad": s.has_pressure_pad}
        rows.append(session_features(rep, {"n_sites": st.n_sites, "sites_per_min": st.sites_per_min, "mean_dwell_s": st.mean_dwell_s}, meta))
    return rows


def features_response() -> FeaturesResponse:
    rows = features()
    return FeaturesResponse(features=[SessionFeatures(**r) for r in rows], n=len(rows), feature_names=list(FEATURE_NAMES), notes=["synthetic sessions (FAKE_DATA=1)"])


def groups_response(by: str) -> GroupsResponse:
    return GroupsResponse(by=by, groups=[GroupStat(**g) for g in group_stats(features(), by)], feature_names=list(FEATURE_NAMES))


def report(session_id: str) -> SummaryReport:
    rng = _rng(session_id, "report")
    s = summary(session_id)
    duration = s.duration_s
    band_times = rng.dirichlet(np.ones(len(PRESSURE_BANDS))) * duration * rng.uniform(0.4, 0.8)
    edges = [(lo, hi) for _, lo, hi in PRESSURE_BANDS_N]
    quad = rng.dirichlet(np.ones(len(QUADRANTS))) * duration * rng.uniform(0.5, 0.9)
    contacts = []
    for lump in FAKE_LUMPS:
        first = float(rng.uniform(5, duration * 0.8)) if rng.random() > 0.15 else None
        near = float(rng.uniform(2, 25)) if first is not None else 0.0
        contacts.append(LumpContact(lump_id=lump.id, time_near_lump_s=round(near, 2), time_to_first_contact_s=first and round(first, 2)))
    mean_p = float(rng.uniform(0.8, 3.0))
    fl = np.asarray(finger_path(session_id, "left").force_n)
    fr = np.asarray(finger_path(session_id, "right").force_n)
    ts = np.asarray(finger_path(session_id, "left").timestamps_s)
    pressure = pressure_summary(np.stack([fl, fr], axis=1), ts)
    return SummaryReport(
        session_id=session_id,
        duration_s=duration,
        area_palpated_pct=round(float(rng.uniform(35, 95)), 1),
        mean_pressure=round(mean_p, 3),
        peak_pressure=round(mean_p * float(rng.uniform(2.5, 5.0)), 3),
        pressure_units=PRESSURE_UNITS,
        time_per_pressure_band=[
            PressureBandTime(band=b, low=lo, high=hi, time_s=round(float(tt), 2))
            for b, (lo, hi), tt in zip(PRESSURE_BANDS, edges, band_times)
        ],
        time_per_quadrant_s={q: round(float(v), 2) for q, v in zip(QUADRANTS, quad)},
        time_under_mound_s={"neg_z": round(float(rng.uniform(0, 6)), 2), "pos_z": round(float(rng.uniform(0, 6)), 2)},
        lump_contacts=contacts,
        pressure=pressure,
    )


# ---------------------------------------------------------------------------
# Pattern analysis and path ML run the real module C code on the fake paths.
# ---------------------------------------------------------------------------

from . import ml as _ml  # noqa: E402
from . import patterns as _patterns  # noqa: E402
from .schemas import PathImagesResponse, PatternsResponse, SimilarityResponse  # noqa: E402

_FAKE_CENTRES = {"neg_z": np.array([0.0, 120.0, -110.0]), "pos_z": np.array([0.0, 120.0, 110.0])}  # the two bumps of fake.mesh()


def _tracking_arrays(session_id: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[dict]]:
    paths = [finger_path(session_id, f) for f in ("left", "right")]
    t = np.asarray(paths[0].timestamps_s)
    positions = np.stack([np.stack([p.x_mm, p.y_mm, p.z_mm], axis=1) for p in paths], axis=1)
    forces = np.stack([np.asarray(p.force_n) for p in paths], axis=1)
    sts = [s.model_dump() for s in sites(session_id, "both").sites]
    return t, positions, forces, sts


def patterns_response(session_id: str) -> PatternsResponse:
    t, positions, forces, sts = _tracking_arrays(session_id)
    out = _patterns.analyse(timestamps=t, positions=positions, forces=forces, sites=sts, centres=_FAKE_CENTRES)
    out["notes"].insert(0, "synthetic session (FAKE_DATA=1): a random walk, so no real pattern is expected")
    return PatternsResponse(session_id=session_id, **out)


def path_images_response(session_id: str, size: int) -> PathImagesResponse:
    t, positions, forces, _ = _tracking_arrays(session_id)
    images, source = _patterns.trajectory_images(positions, forces, t, _FAKE_CENTRES, size)
    return PathImagesResponse(
        session_id=session_id, source=source, size=size,
        views={k: _patterns.png_b64(v) for k, v in images.items()},
        bounds_mm={k: [list(a) for a in v] for k, v in _patterns.VIEW_BOUNDS.items()},
    )


_similarity_cache: dict[str, SimilarityResponse] = {}


def similarity_response() -> SimilarityResponse:
    """Cross-session analysis of the 14 fake sessions (PCA embedding, computed once per process)."""
    if "fake" not in _similarity_cache:
        inputs = []
        for sid in fake_ids():
            t, positions, forces, sts = _tracking_arrays(sid)
            pat = _patterns.analyse(timestamps=t, positions=positions, forces=forces, sites=sts, centres=_FAKE_CENTRES)
            inputs.append({"session_id": sid, "timestamps": t, "positions": positions, "forces": forces, "centres": _FAKE_CENTRES, "region_string": pat["region_string"]})
        out = _ml.analyse_sessions(inputs, allow_cae=False)
        out["notes"].insert(0, "synthetic sessions (FAKE_DATA=1); PCA embedding instead of the autoencoder")
        _similarity_cache["fake"] = SimilarityResponse(**out)
    return _similarity_cache["fake"]
