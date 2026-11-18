import pytest
from pydantic import ValidationError

from app.api import schemas


def _summary(**kw):
    base = dict(
        id="S1",
        participant={"id": "P1", "role": "student", "experience_level": "novice"},
        date="2021-09-08",
        sample_rate_hz=12.0,
        n_frames=100,
        n_sensors=2288,
        duration_s=8.25,
        has_pressure_pad=True,
        has_finger_tracking=True,
    )
    base.update(kw)
    return base


def test_session_summary_and_list_validate():
    s = schemas.SessionSummary(**_summary())
    lst = schemas.SessionList(sessions=[s], total=1)
    assert lst.total == 1
    with pytest.raises(ValidationError):
        schemas.SessionList(sessions=[s], total=2)


def test_session_summary_rejects_bad_values():
    with pytest.raises(ValidationError):
        schemas.SessionSummary(**_summary(sample_rate_hz=0))
    with pytest.raises(ValidationError):
        schemas.SessionSummary(**_summary(n_frames=-1))


def test_heatmap_shape_is_enforced():
    ok = schemas.HeatmapResponse(session_id="S1", kind="coverage", n_rows=2, n_cols=3, values=[[0, 0, 0], [1, 1, 1]], units="fraction")
    assert ok.n_cols == 3
    with pytest.raises(ValidationError):
        schemas.HeatmapResponse(session_id="S1", kind="coverage", n_rows=2, n_cols=3, values=[[0, 0], [1, 1, 1]], units="fraction")


def test_pressure_series_lengths_must_match():
    with pytest.raises(ValidationError):
        schemas.PressureSeriesResponse(session_id="S1", source="pad_total", timestamps_s=[0, 1], pressure=[1], units="N")


def test_finger_path_lengths_must_match():
    ok = schemas.FingerPathResponse(session_id="S1", finger="left", timestamps_s=[0, 1], x_mm=[0, 1], y_mm=[0, 1], z_mm=[0, 1], force_n=[0, 1], navel_mm=(1, 2, 3))
    assert ok.finger == "left"
    with pytest.raises(ValidationError):
        schemas.FingerPathResponse(session_id="S1", finger="left", timestamps_s=[0, 1], x_mm=[0], y_mm=[0, 1], z_mm=[0, 1], force_n=[0, 1], navel_mm=(1, 2, 3))


def test_mesh_face_indices_checked():
    al = {"method": "m", "median_residual_mm": 1, "p90_residual_mm": 2, "estimated": True}
    ok = schemas.MeshResponse(frame="trakSTAR_mm", source="s", alignment=al, n_vertices=3, n_faces=1, vertices=[(0, 0, 0), (1, 0, 0), (0, 1, 0)], faces=[(0, 1, 2)], navel_mm=(0, 0, 0))
    assert ok.n_faces == 1
    with pytest.raises(ValidationError):
        schemas.MeshResponse(frame="trakSTAR_mm", source="s", alignment=al, n_vertices=3, n_faces=1, vertices=[(0, 0, 0), (1, 0, 0), (0, 1, 0)], faces=[(0, 1, 5)], navel_mm=(0, 0, 0))
    with pytest.raises(ValidationError):
        schemas.MeshResponse(frame="trakSTAR_mm", source="s", alignment=al, n_vertices=3, n_faces=1, vertices=[(0, 0, 0), (1, 0, 0), (0, 1, 0)], faces=[(0, 1, 2)], navel_mm=(0, 0, 0), breast_region=[1, 0])


def test_pad_frames_size_checked():
    import base64

    ok = schemas.PadFramesResponse(session_id="S", n_rows=2, n_cols=2, timestamps_s=[0, 1], vmax=1, units="u", frames_b64=base64.b64encode(bytes(8)).decode())
    assert ok.encoding == "base64-uint8"
    with pytest.raises(ValidationError):
        schemas.PadFramesResponse(session_id="S", n_rows=2, n_cols=2, timestamps_s=[0, 1], vmax=1, units="u", frames_b64=base64.b64encode(bytes(7)).decode())


def test_report_requires_all_quadrants():
    kw = dict(
        session_id="S1",
        duration_s=10,
        area_palpated_pct=50,
        mean_pressure=1,
        peak_pressure=3,
        pressure_units="N",
        time_per_pressure_band=[{"band": "light", "low": 0, "high": 1, "time_s": 2}],
        lump_contacts=[],
    )
    full = {q: 1.0 for q in schemas.QUADRANTS}
    assert schemas.SummaryReport(**kw, time_per_quadrant_s=full).duration_s == 10
    with pytest.raises(ValidationError):
        schemas.SummaryReport(**kw, time_per_quadrant_s={"upper_outer": 1.0})
