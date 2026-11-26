"""Real mode (no FAKE_DATA) against a temporary data dir built from data/sample."""

import io
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.index import BASE_URL, app

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"


@pytest.fixture
def real_data(tmp_path, monkeypatch):
    data = tmp_path / "data"
    (data / "raw").mkdir(parents=True)
    for name in ("sample_session_tracker_only.csv", "sample_session_with_pad.csv"):
        shutil.copy(SAMPLE / name, data / "raw" / name)
    shutil.copy(SAMPLE / "metadata.csv", data / "metadata.csv")
    monkeypatch.delenv("FAKE_DATA", raising=False)
    monkeypatch.setenv("PALPATION_DATA_DIR", str(data))
    monkeypatch.setenv("PALPATION_AUTH", "0")
    return data


@pytest.fixture
def client(real_data):
    return TestClient(app, base_url=BASE_URL)


def _ingest_all(real_data):
    from api.data import io as data_io

    for name in ("sample_session_tracker_only.csv", "sample_session_with_pad.csv"):
        data_io.ingest(real_data / "raw" / name, real_data / "metadata.csv", real_data / "processed")


def test_list_before_and_after_ingest(client, real_data):
    body = client.get("/sessions").json()
    assert body["total"] == 2 and all(not s["has_finger_tracking"] for s in body["sessions"])
    _ingest_all(real_data)
    body = client.get("/sessions").json()
    by_id = {s["id"]: s for s in body["sessions"]}
    assert by_id["SAMPLE-A"]["n_frames"] == 24 and by_id["SAMPLE-A"]["has_pressure_pad"] is False
    assert by_id["SAMPLE-B"]["n_sensors"] == 2288 and by_id["SAMPLE-B"]["has_pressure_pad"] is True
    assert by_id["SAMPLE-A"]["date"] == "2021-09-08"


def test_detail_404_and_409(client, real_data):
    assert client.get("/sessions/NOPE").status_code == 404
    r = client.get("/sessions/SAMPLE-A")
    assert r.status_code == 200 and r.json()["ingested"] is False
    assert client.get("/sessions/SAMPLE-A/pressure").status_code == 409  # not ingested yet


def test_pressure_and_heatmap_from_real_pipeline(client, real_data):
    _ingest_all(real_data)
    r = client.get("/sessions/SAMPLE-B/pressure", params={"source": "finger_force_left"})
    assert r.status_code == 200
    body = r.json()
    assert len(body["timestamps_s"]) == len(body["pressure"]) == 12 and body["units"] == "N"
    assert body["timestamps_s"][0] == 0.0 and min(body["pressure"]) >= 0
    r = client.get("/sessions/SAMPLE-B/pressure", params={"source": "pad_total"})
    assert r.status_code == 200 and len(r.json()["pressure"]) == 12
    assert client.get("/sessions/SAMPLE-A/pressure", params={"source": "pad_total"}).status_code == 404  # no pad

    for kind in ("coverage", "mean_pressure", "peak_pressure"):
        r = client.get("/sessions/SAMPLE-B/heatmap", params={"kind": kind})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["n_rows"] == 44 and body["n_cols"] == 52 and len(body["values"]) == 44
    assert client.get("/sessions/SAMPLE-A/heatmap").status_code == 404


def test_finger_path_from_real_pipeline(client, real_data):
    _ingest_all(real_data)
    r = client.get("/sessions/SAMPLE-A/path", params={"finger": "left"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["x_mm"]) == 24 and body["timestamps_s"][0] == 0.0
    assert body["navel_mm"] == [174.5, 56.4, -16.4]
    assert body["n_invalid_frames"] == 0  # synthetic sample stays inside ±300 mm
    assert client.get("/sessions/SAMPLE-A/path").status_code == 200  # default finger
    assert client.get("/sessions/SAMPLE-B/path", params={"finger": "right"}).status_code == 200
    assert body["model_offset_mm"] is None
    model = real_data / "model"
    model.mkdir(exist_ok=True)
    (model / "session_offsets.json").write_text('{"SAMPLE-A": {"model_offset_mm": [1.5, -2.0, 0.5], "median_residual_mm": 3, "n_contact": 120}}')
    assert client.get("/sessions/SAMPLE-A/path").json()["model_offset_mm"] == [1.5, -2.0, 0.5]


def test_mesh_404_without_model_then_served(client, real_data):
    assert client.get("/model/mesh").status_code == 404
    model = real_data / "model"
    model.mkdir()
    (model / "breast_mesh.json").write_text(
        '{"frame":"trakSTAR_mm","source":"t.obj","alignment":{"method":"m","median_residual_mm":1,"p90_residual_mm":2,"estimated":true},'
        '"n_vertices":3,"n_faces":1,"vertices":[[0,0,0],[1,0,0],[0,1,0]],"faces":[[0,1,2]]}'
    )
    r = client.get("/model/mesh")
    assert r.status_code == 200 and r.json()["n_faces"] == 1 and r.json()["navel_mm"] == [174.5, 56.4, -16.4]


def test_pad_frames_from_real_pipeline(client, real_data):
    import base64

    _ingest_all(real_data)
    r = client.get("/sessions/SAMPLE-B/pad_frames", params={"max_frames": 10})
    assert r.status_code == 200, r.text
    body = r.json()
    n = len(body["timestamps_s"])
    assert n == 6 and body["timestamps_s"][0] == 0.0  # 12 frames, step 2
    assert len(base64.b64decode(body["frames_b64"])) == n * 2288 and body["vmax"] > 0
    assert client.get("/sessions/SAMPLE-A/pad_frames").status_code == 404  # no pad


def test_sites_from_real_pipeline(client, real_data):
    _ingest_all(real_data)
    r = client.get("/sessions/SAMPLE-A/sites", params={"finger": "both"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["n_sites"] == len(body["sites"]) and body["mean_dwell_s"] >= 0


def test_features_table_real(client, real_data):
    assert client.get("/analysis/features").json()["n"] == 0  # nothing ingested yet
    _ingest_all(real_data)
    f = client.get("/analysis/features").json()
    assert f["n"] == 2 and {r["session_id"] for r in f["features"]} == {"SAMPLE-A", "SAMPLE-B"}
    assert any("metadata" not in n for n in f["notes"])  # roles are set in the sample metadata
    g = client.get("/analysis/groups", params={"by": "has_pressure_pad"}).json()
    assert [x["group"] for x in g["groups"]] == ["no pad", "pad"]


def test_video_mapping(client, real_data):
    r = client.get("/sessions/SAMPLE-A")
    assert r.status_code == 200 and r.json()["video_available"] is False
    assert client.get("/sessions/SAMPLE-A/video").status_code == 404
    meta = (real_data / "metadata.csv").read_text().splitlines()
    meta[0] += ",video_file,video_offset_s"
    meta[1] += ",a.mp4,2.5"
    meta[2] += ",,"
    (real_data / "metadata.csv").write_text("\n".join(meta) + "\n")
    assert client.get("/sessions/SAMPLE-A").json()["video_available"] is False  # mapped but file missing
    (real_data / "videos").mkdir()
    (real_data / "videos" / "a.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    d = client.get("/sessions/SAMPLE-A").json()
    assert d["video_available"] is True and d["video_file"] == "a.mp4" and d["video_offset_s"] == 2.5
    v = client.get("/sessions/SAMPLE-A/video")
    assert v.status_code == 200 and v.headers["content-type"].startswith("video/mp4")


def test_report_from_module_c_baseline(client, real_data):
    _ingest_all(real_data)
    r = client.get("/sessions/SAMPLE-B/report")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pressure_units"] == "N" and body["duration_s"] > 0
    assert [b["band"] for b in body["time_per_pressure_band"]] == ["light", "medium", "deep"]
    assert set(body["time_per_quadrant_s"]) == {"upper_outer", "upper_inner", "lower_outer", "lower_inner"}
    assert body["lump_contacts"] == [] and any("lumps" in n for n in body["notes"])
    (real_data / "lumps.csv").write_text("lump_id,x,y,z,radius\nL1,200,100,0,8\n")
    body = client.get("/sessions/SAMPLE-B/report").json()
    assert body["lump_contacts"][0]["lump_id"] == "L1"


def test_upload_ingests_into_data_dir(client, real_data):
    raw = (SAMPLE / "sample_session_tracker_only.csv").read_bytes()
    r = client.post(
        "/sessions",
        files={"file": ("ID099.csv", io.BytesIO(raw), "text/csv")},
        data={"participant_id": "P99", "role": "student", "experience_level": "novice", "date": "2026-11-18"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["id"] == "ID099" and body["status"] == "ingested"
    assert (real_data / "raw" / "ID099.csv").is_file() and (real_data / "processed" / "ID099.parquet").is_file()
    ids = [s["id"] for s in client.get("/sessions").json()["sessions"]]
    assert "ID099" in ids
    # same file again is a conflict
    r = client.post(
        "/sessions",
        files={"file": ("ID099.csv", io.BytesIO(raw), "text/csv")},
        data={"participant_id": "P99", "role": "student", "experience_level": "novice", "date": "2026-11-18"},
    )
    assert r.status_code == 409


def test_missing_metadata_is_503(tmp_path, monkeypatch):
    monkeypatch.delenv("FAKE_DATA", raising=False)
    monkeypatch.setenv("PALPATION_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PALPATION_AUTH", "0")
    assert TestClient(app, base_url=BASE_URL).get("/sessions").status_code == 503


def test_video_listing_and_assignment(client, real_data):
    _ingest_all(real_data)
    assert client.get("/videos").json() == {"videos": []}
    assert client.get("/sessions/SAMPLE-A").json()["video_available"] is False
    vdir = real_data / "videos"
    vdir.mkdir()
    (vdir / "clip.mp4").write_bytes(b"\x00" * 64)  # not a real movie: header fields stay None
    body = client.get("/videos").json()
    assert [v["file"] for v in body["videos"]] == ["clip.mp4"] and body["videos"][0]["sessions"] == []
    r = client.put("/sessions/SAMPLE-A/video", json={"video_file": "clip.mp4", "video_offset_s": 12.5})
    assert r.status_code == 200
    d = r.json()
    assert d["video_file"] == "clip.mp4" and d["video_offset_s"] == 12.5 and d["video_available"] is True
    assert client.get("/videos").json()["videos"][0]["sessions"] == ["SAMPLE-A"]
    assert client.get("/sessions/SAMPLE-A/video").status_code == 200
    assert "video_file" in (real_data / "metadata.csv").read_text()
    assert client.put("/sessions/SAMPLE-A/video", json={"video_file": "nope.mp4"}).status_code == 404
    assert client.put("/sessions/SAMPLE-A/video", json={"video_file": "../clip.mp4"}).status_code == 404
    r = client.put("/sessions/SAMPLE-A/video", json={"video_file": None})
    assert r.status_code == 200 and r.json()["video_file"] is None and r.json()["video_available"] is False
