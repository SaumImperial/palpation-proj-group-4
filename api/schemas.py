"""Pydantic response schemas: the contract between backend and frontend.

Any change here is a breaking change for ``app/lib/api.js`` and must be
made in the same PR. Field names are snake_case on the wire.
"""

from __future__ import annotations

import base64
from datetime import date as Date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

QUADRANTS: tuple[str, ...] = ("upper_outer", "upper_inner", "lower_outer", "lower_inner")

PRESSURE_BANDS: tuple[str, ...] = ("light", "medium", "deep")


class ParticipantOut(BaseModel):
    id: str
    role: str = Field(description="e.g. student, clinician")
    experience_level: str = Field(description="e.g. novice, intermediate, expert")


class LumpOut(BaseModel):
    id: str
    position: tuple[float, float, float] = Field(description="centre (x, y, z) in mm")
    radius: float = Field(gt=0, description="mm")


class SessionSummary(BaseModel):
    """One row of GET /sessions."""

    id: str
    participant: ParticipantOut
    date: Date | None = Field(default=None, description="None when the recording date is unknown")
    sample_rate_hz: float = Field(gt=0)
    n_frames: int = Field(ge=0)
    n_sensors: int = Field(ge=0, description="0 when the session has no pressure pad data")
    duration_s: float = Field(ge=0)
    has_pressure_pad: bool
    has_finger_tracking: bool


class SessionList(BaseModel):
    """GET /sessions"""

    sessions: list[SessionSummary]
    total: int = Field(ge=0)

    @model_validator(mode="after")
    def _total_matches(self) -> "SessionList":
        if self.total != len(self.sessions):
            raise ValueError("total must equal len(sessions)")
        return self


class SessionDetail(SessionSummary):
    """GET /sessions/{id}"""

    lumps: list[LumpOut] = Field(default_factory=list)
    source_file: str | None = None
    notes: str | None = None
    ingested: bool = Field(description="True when a parquet cache entry exists")
    video_file: str | None = Field(default=None, description="file name under data/videos mapped in metadata.csv")
    video_offset_s: float = Field(default=0.0, description="seconds to add to session time to get video time (video started earlier => positive)")
    video_available: bool = Field(default=False, description="True when the mapped video file exists on the server")


class SessionCreateResponse(BaseModel):
    """POST /sessions (multipart: ``file`` + ``participant_id``, ``role``,
    ``experience_level``, ``date``, optional ``notes``)."""

    id: str
    filename: str
    n_bytes: int = Field(ge=0)
    status: Literal["accepted", "ingested", "rejected"]
    message: str = ""


class HeatmapResponse(BaseModel):
    """GET /sessions/{id}/heatmap?kind=coverage|mean_pressure|peak_pressure"""

    session_id: str
    kind: Literal["coverage", "mean_pressure", "peak_pressure"]
    n_rows: int = Field(gt=0)
    n_cols: int = Field(gt=0)
    values: list[list[float]] = Field(description="n_rows lists of n_cols floats, row 0 at the top")
    units: str = Field(description="'fraction' for coverage, pressure units otherwise")

    @model_validator(mode="after")
    def _shape_matches(self) -> "HeatmapResponse":
        if len(self.values) != self.n_rows or any(len(r) != self.n_cols for r in self.values):
            raise ValueError("values must be n_rows x n_cols")
        return self


class PressureSeriesResponse(BaseModel):
    """GET /sessions/{id}/pressure?source=pad_total|finger_force_left|finger_force_right"""

    session_id: str
    source: Literal["pad_total", "finger_force_left", "finger_force_right"]
    timestamps_s: list[float]
    pressure: list[float]
    units: str

    @model_validator(mode="after")
    def _same_length(self) -> "PressureSeriesResponse":
        if len(self.timestamps_s) != len(self.pressure):
            raise ValueError("timestamps_s and pressure must have the same length")
        return self


class PressureBand(BaseModel):
    band: str = Field(description="light | medium | deep")
    low: float = Field(ge=0, description="lower edge in newtons (inclusive)")
    high: float | None = Field(default=None, description="upper edge in newtons (exclusive), None for open-ended")


class PalpationSite(BaseModel):
    index: int = Field(ge=1, description="order in the search pattern (1 = first press)")
    finger: Literal["left", "right"]
    t_start: float = Field(ge=0)
    t_end: float = Field(ge=0)
    duration_s: float = Field(ge=0)
    x_mm: float
    y_mm: float
    z_mm: float
    peak_force_n: float = Field(ge=0)
    mean_force_n: float = Field(ge=0)
    band: str | None = Field(description="band of the peak force")


class SitesResponse(BaseModel):
    """GET /sessions/{id}/sites?finger=left|right|both: palpation sites in time order (the search pattern)."""

    session_id: str
    finger: Literal["left", "right", "both"]
    sites: list[PalpationSite]
    n_sites: int = Field(ge=0)
    mean_dwell_s: float = Field(ge=0)
    sites_per_min: float = Field(ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> "SitesResponse":
        if self.n_sites != len(self.sites):
            raise ValueError("n_sites must equal len(sites)")
        starts = [s.t_start for s in self.sites]
        if starts != sorted(starts):
            raise ValueError("sites must be in time order")
        return self


class PressureBandsResponse(BaseModel):
    """GET /config/pressure_bands: the force bands used across the app."""

    units: Literal["N"] = "N"
    bands: list[PressureBand]
    provisional: bool = Field(description="True until the lab provides calibrated edges")


class FingerPathResponse(BaseModel):
    """GET /sessions/{id}/path?finger=left|right

    Positions are in the trakSTAR frame in mm (y up; top view: z right, x down).
    ``force_n`` is the glitch-clipped finger force so the UI can mark contact.
    """

    session_id: str
    finger: Literal["left", "right"]
    timestamps_s: list[float]
    x_mm: list[float]
    y_mm: list[float]
    z_mm: list[float]
    force_n: list[float]
    navel_mm: tuple[float, float, float] = Field(description="reference point of the model, same frame")
    model_offset_mm: tuple[float, float, float] | None = Field(
        default=None, description="shift to apply to the breast model for this session (fitted), None = shared alignment"
    )
    pressure_bands: list[PressureBand] = Field(default_factory=list, description="force bands, ascending; below the first low is no contact")
    n_invalid_frames: int = Field(default=0, ge=0, description="frames whose tracked position was sensor noise (beyond ±300 mm) and were replaced by the last valid one")
    under_mound: list[int] = Field(default_factory=list, description="1 per frame when the pressing fingertip is estimated to be under the lifted breast (empty when no model)")

    @model_validator(mode="after")
    def _same_length(self) -> "FingerPathResponse":
        n = len(self.timestamps_s)
        if not (len(self.x_mm) == len(self.y_mm) == len(self.z_mm) == len(self.force_n) == n):
            raise ValueError("timestamps_s, x_mm, y_mm, z_mm and force_n must have the same length")
        if self.under_mound and len(self.under_mound) != n:
            raise ValueError("under_mound must be empty or one entry per frame")
        return self


class MeshAlignment(BaseModel):
    method: str
    median_residual_mm: float = Field(ge=0)
    p90_residual_mm: float = Field(ge=0)
    estimated: bool = Field(description="True until the lab confirms the mesh-to-tracker transform")


class MeshResponse(BaseModel):
    """GET /model/mesh: the breast model surface in the tracker frame (mm)."""

    frame: Literal["trakSTAR_mm"]
    source: str
    alignment: MeshAlignment
    n_vertices: int = Field(gt=0)
    n_faces: int = Field(gt=0)
    vertices: list[tuple[float, float, float]]
    faces: list[tuple[int, int, int]]
    navel_mm: tuple[float, float, float]
    top_surface: list[int] | None = Field(default=None, description="1 per vertex on the upward-facing surface")
    breast_region: list[int] | None = Field(default=None, description="1 per vertex on a breast mound (geometric estimate)")

    @model_validator(mode="after")
    def _consistent(self) -> "MeshResponse":
        if len(self.vertices) != self.n_vertices or len(self.faces) != self.n_faces:
            raise ValueError("n_vertices / n_faces must match the arrays")
        for name in ("top_surface", "breast_region"):
            arr = getattr(self, name)
            if arr is not None and len(arr) != self.n_vertices:
                raise ValueError(f"{name} must have one entry per vertex")
        if self.faces and max(max(f) for f in self.faces) >= self.n_vertices:
            raise ValueError("face index out of range")
        return self


class PadFramesResponse(BaseModel):
    """GET /sessions/{id}/pad_frames?max_frames=600

    Time-downsampled pressure pad frames for animation. ``frames_b64`` is
    base64 of ``len(timestamps_s) * n_rows * n_cols`` unsigned bytes, frame by
    frame, row-major; a byte ``b`` means ``b / 255 * vmax`` in ``units``.
    Values are the rise above each sensor's resting level (see module B).
    """

    session_id: str
    n_rows: int = Field(gt=0)
    n_cols: int = Field(gt=0)
    timestamps_s: list[float]
    vmax: float = Field(ge=0, description="value mapped to byte 255")
    units: str
    encoding: Literal["base64-uint8"] = "base64-uint8"
    frames_b64: str

    @model_validator(mode="after")
    def _size_matches(self) -> "PadFramesResponse":
        expected = len(self.timestamps_s) * self.n_rows * self.n_cols
        if len(base64.b64decode(self.frames_b64, validate=True)) != expected:
            raise ValueError("frames_b64 must decode to n_frames * n_rows * n_cols bytes")
        return self


class PressureBandTime(BaseModel):
    band: str = Field(description="one of PRESSURE_BANDS")
    low: float = Field(ge=0, description="band lower bound, pressure units")
    high: float | None = Field(default=None, description="band upper bound, None for open-ended")
    time_s: float = Field(ge=0)


class LumpContact(BaseModel):
    lump_id: str
    time_near_lump_s: float = Field(ge=0, description="time with a finger within the lump radius + margin")
    time_to_first_contact_s: float | None = Field(default=None, ge=0, description="None if never contacted")


class ForceStats(BaseModel):
    mean: float = Field(ge=0)
    median: float = Field(ge=0)
    p90: float = Field(ge=0)
    max: float = Field(ge=0)
    std: float = Field(ge=0)
    contact_time_s: float = Field(ge=0)
    impulse_ns: float = Field(ge=0, description="integral of force over contact time, N·s")
    contact_share: float = Field(ge=0, le=1, description="contact time over session duration")


class PressureSummary(BaseModel):
    overall: ForceStats = Field(description="stronger finger per frame")
    per_finger: dict[str, ForceStats] = Field(description="keys left, right")


class SummaryReport(BaseModel):
    """GET /sessions/{id}/report: the per-session summary."""

    session_id: str
    duration_s: float = Field(ge=0)
    area_palpated_pct: float = Field(ge=0, le=100)
    mean_pressure: float = Field(ge=0)
    peak_pressure: float = Field(ge=0)
    pressure_units: str
    time_per_pressure_band: list[PressureBandTime]
    time_per_quadrant_s: dict[str, float] = Field(description="keys are QUADRANTS")
    time_under_mound_s: dict[str, float] = Field(default_factory=dict, description="seconds palpating beneath each breast mound (keys neg_z, pos_z), geometric estimate")
    lump_contacts: list[LumpContact]
    pressure: PressureSummary | None = Field(default=None, description="detailed force statistics over contact frames")
    notes: list[str] = Field(default_factory=list, description="how estimated fields were computed and what is still missing")

    @model_validator(mode="after")
    def _quadrants(self) -> "SummaryReport":
        if set(self.time_per_quadrant_s) != set(QUADRANTS):
            raise ValueError(f"time_per_quadrant_s keys must be exactly {QUADRANTS}")
        return self


class SessionFeatures(BaseModel):
    """One row of the per-session feature table (module C)."""

    session_id: str
    participant_id: str
    role: str
    experience_level: str
    has_pressure_pad: bool
    duration_s: float = Field(ge=0)
    area_palpated_pct: float = Field(ge=0, le=100)
    mean_pressure: float = Field(ge=0)
    median_pressure: float = Field(ge=0)
    p90_pressure: float = Field(ge=0)
    peak_pressure: float = Field(ge=0)
    std_pressure: float = Field(ge=0)
    contact_share: float = Field(ge=0, le=1)
    impulse_ns: float = Field(ge=0)
    left_mean_pressure: float = Field(ge=0)
    right_mean_pressure: float = Field(ge=0)
    light_frac: float = Field(ge=0, le=1)
    medium_frac: float = Field(ge=0, le=1)
    deep_frac: float = Field(ge=0, le=1)
    n_sites: int = Field(ge=0)
    sites_per_min: float = Field(ge=0)
    mean_dwell_s: float = Field(ge=0)
    upper_outer_s: float = Field(ge=0)
    upper_inner_s: float = Field(ge=0)
    lower_outer_s: float = Field(ge=0)
    lower_inner_s: float = Field(ge=0)
    under_mound_s: float = Field(default=0.0, ge=0)


class FeaturesResponse(BaseModel):
    """GET /analysis/features"""

    features: list[SessionFeatures]
    n: int = Field(ge=0)
    feature_names: list[str]
    notes: list[str] = Field(default_factory=list)


class GroupStat(BaseModel):
    group: str
    n: int = Field(ge=1)
    session_ids: list[str]
    means: dict[str, float]
    sds: dict[str, float]


class GroupsResponse(BaseModel):
    """GET /analysis/groups?by=role|experience_level|has_pressure_pad"""

    by: Literal["role", "experience_level", "has_pressure_pad"]
    groups: list[GroupStat]
    feature_names: list[str]


class VideoFile(BaseModel):
    file: str
    size_mb: float = Field(ge=0)
    duration_s: float | None = Field(default=None, ge=0)
    created: str | None = Field(default=None, description="recording start from the file's movie header, UTC, ISO 8601")
    sessions: list[str] = Field(default_factory=list, description="sessions this file is mapped to")


class VideoListResponse(BaseModel):
    """GET /videos: clips available under data/videos for assignment."""

    videos: list[VideoFile]


class VideoAssignRequest(BaseModel):
    """PUT /sessions/{id}/video"""

    video_file: str | None = Field(default=None, description="file name under data/videos, or null to unmap")
    video_offset_s: float = Field(default=0.0, description="seconds added to session time to get video time")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class MeResponse(BaseModel):
    username: str
    auth_required: bool


class HealthResponse(BaseModel):
    status: Literal["ok"]
    fake_data: bool
    auth_required: bool = False


# ---------------------------------------------------------------------------
# Search-pattern analysis (api/patterns.py) and path machine learning (api/ml.py)
# ---------------------------------------------------------------------------


class HeadingStats(BaseModel):
    """Circular statistics of the fingertip heading in the top view (0 deg = +z, 90 deg = towards the feet)."""

    n_steps: int = Field(ge=0)
    path_length_mm: float = Field(ge=0)
    bin_edges_deg: list[float]
    rose_counts: list[int]
    rose_share: list[float]
    mean_direction_deg: float
    resultant_length: float = Field(ge=0, le=1)
    mean_axis_deg: float
    axial_resultant_length: float = Field(ge=0, le=1)
    head_feet_share: float = Field(ge=0, le=1)
    across_share: float = Field(ge=0, le=1)
    reversals: int = Field(ge=0)
    reversals_per_100mm: float = Field(ge=0)
    tortuosity: float = Field(ge=0, description="raw over smoothed path length: local circling at each site")
    radial_share: float | None = Field(default=None, ge=0, le=1)
    tangential_share: float | None = Field(default=None, ge=0, le=1)
    rotation_consistency: float | None = Field(default=None, ge=0, le=1)
    rotation_sense: str | None = None
    mean_radius_mm: float | None = None


class PatternScores(BaseModel):
    strip: float = Field(ge=0)
    circular: float = Field(ge=0)
    radial: float = Field(ge=0)
    label: str = Field(description="strip | circular | radial | mixed | too short")
    confidence: float = Field(ge=0)


class SequenceSummary(BaseModel):
    n_visits: int = Field(ge=0)
    n_regions_visited: int = Field(ge=0)
    first_visit_order: list[str]
    revisits: int = Field(ge=0)
    dwell_s: dict[str, float]
    string: str


class PartStats(BaseModel):
    """One part of the examination (whole, a breast, an episode or a phase)."""

    index: int | None = None
    name: str | None = None
    t_start: float = Field(ge=0)
    t_end: float = Field(ge=0)
    active_s: float = Field(ge=0)
    breast: str | None = None
    breast_share: float = Field(ge=0, le=1)
    n_sites: int = Field(ge=0)
    mean_force_n: float = Field(ge=0)
    peak_force_n: float = Field(ge=0)
    path_length_mm: float = Field(ge=0)
    speed_mm_s: float = Field(ge=0)
    heading: HeadingStats
    pattern: PatternScores
    sequence: SequenceSummary


class RegionVisit(BaseModel):
    region: str
    t_start: float = Field(ge=0)
    t_end: float = Field(ge=0)
    n: int = Field(ge=1)


class TransitionMatrix(BaseModel):
    regions: list[str]
    counts: list[list[int]]
    probabilities: list[list[float]]
    n_transitions: int = Field(ge=0)
    transition_entropy_bits: float = Field(ge=0)
    stationary_entropy_bits: float = Field(ge=0)
    transition_entropy_norm: float = Field(ge=0, le=1)
    stationary_entropy_norm: float = Field(ge=0, le=1)


class PatternsResponse(BaseModel):
    """GET /sessions/{id}/patterns: the search pattern of one examination, part by part."""

    session_id: str
    source: Literal["contact", "motion"] = Field(description="frames the analysis is built on")
    n_active_frames: int = Field(ge=0)
    active_share: float = Field(ge=0, le=1)
    overall: PartStats | dict
    per_breast: dict[str, PartStats]
    episodes: list[PartStats]
    phases: list[PartStats]
    visits: list[RegionVisit]
    region_string: str
    transitions: TransitionMatrix
    notes: list[str]
    references: dict[str, str]


class PathImagesResponse(BaseModel):
    """GET /sessions/{id}/path_images: the trajectory drawn in three orthographic views (PNG, base64)."""

    session_id: str
    source: Literal["contact", "motion"]
    size: int = Field(gt=0)
    views: dict[str, str] = Field(description="view name -> base64 PNG (8-bit grey)")
    bounds_mm: dict[str, list[list[float | str]]] = Field(description="view -> [[axis, low, high], [axis, low, high]]")


class MotifRepresentative(BaseModel):
    session_id: str
    t_start: float = Field(ge=0)
    t_end: float = Field(ge=0)
    views: dict[str, str]


class MotifWindow(BaseModel):
    t_start: float = Field(ge=0)
    t_end: float = Field(ge=0)
    cluster: int = Field(ge=0)


class Motifs(BaseModel):
    n_windows: int = Field(ge=0)
    window_s: float
    stride: float
    image_size: int
    embedding: dict
    clustering: dict
    k: int = Field(ge=1)
    cluster_sizes: list[int]
    representatives: list[MotifRepresentative | None]
    timelines: dict[str, list[MotifWindow]]
    histograms: dict[str, list[float]]


class SimilarityMethod(BaseModel):
    description: str
    distances: list[list[float]]
    clusters: dict[str, int]
    clustering: dict
    map: dict[str, list[float]]
    nearest: dict[str, list[dict]]


class SimilarityResponse(BaseModel):
    """GET /analysis/similarity: motion motifs and session-to-session distances (four methods)."""

    session_ids: list[str]
    motifs: Motifs
    methods: dict[str, SimilarityMethod]
    notes: list[str]
    references: dict[str, str]
