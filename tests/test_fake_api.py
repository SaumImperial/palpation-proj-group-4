import io

from api import fake
from api.data.models import LayoutV1

N_PAD = LayoutV1.N_ROWS * LayoutV1.N_COLS


def test_health_reports_fake_mode_on(fake_client):
    body = fake_client.get("/health").json()
    assert body["status"] == "ok" and body["fake_data"] is True and "auth_required" in body


def test_health_reports_fake_mode_off(real_client):
    body = real_client.get("/health").json()
    assert body["status"] == "ok" and body["fake_data"] is False


def test_list_sessions_returns_14(fake_client):
    r = fake_client.get("/sessions")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 14 and len(body["sessions"]) == 14
    first = body["sessions"][0]
    assert first["id"] == "FAKE-001"
    assert set(first) >= {"id", "participant", "date", "sample_rate_hz", "n_frames", "n_sensors", "duration_s"}
    assert first["sample_rate_hz"] == 12.0


def test_list_is_deterministic(fake_client):
    assert fake_client.get("/sessions").json() == fake_client.get("/sessions").json()


def test_get_session_detail(fake_client):
    r = fake_client.get("/sessions/FAKE-010")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "FAKE-010"
    assert body["has_pressure_pad"] is True and body["n_sensors"] == N_PAD
    assert len(body["lumps"]) == 3
    assert fake_client.get("/sessions/FAKE-003").json()["n_sensors"] == 0


def test_unknown_session_is_404(fake_client):
    assert fake_client.get("/sessions/NOPE").status_code == 404
    assert fake_client.get("/sessions/NOPE/report").status_code == 404


def test_upload_session(fake_client):
    r = fake_client.post(
        "/sessions",
        files={"file": ("ID099.csv", io.BytesIO(b"0,1,2\n"), "text/csv")},
        data={"participant_id": "P99", "role": "student", "experience_level": "novice", "date": "2026-11-18"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["filename"] == "ID099.csv" and body["n_bytes"] == 6 and body["status"] == "accepted"


def test_heatmap_shape(fake_client):
    for kind in ("coverage", "mean_pressure", "peak_pressure"):
        r = fake_client.get(f"/sessions/FAKE-012/heatmap", params={"kind": kind})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["n_rows"] == 44 and body["n_cols"] == 52
        assert len(body["values"]) == 44 and all(len(row) == 52 for row in body["values"])
        assert all(v >= 0 for row in body["values"] for v in row)
    assert fake_client.get("/sessions/FAKE-012/heatmap", params={"kind": "bogus"}).status_code == 422


def test_pressure_series_matches_session_length(fake_client):
    n_frames = fake_client.get("/sessions/FAKE-005").json()["n_frames"]
    r = fake_client.get("/sessions/FAKE-005/pressure")
    assert r.status_code == 200
    body = r.json()
    assert len(body["timestamps_s"]) == len(body["pressure"]) == n_frames
    assert body["timestamps_s"][0] == 0.0 and min(body["pressure"]) >= 0


def test_finger_path_matches_session_length(fake_client):
    n_frames = fake_client.get("/sessions/FAKE-007").json()["n_frames"]
    for finger in ("left", "right"):
        r = fake_client.get("/sessions/FAKE-007/path", params={"finger": finger})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["finger"] == finger
        assert len(body["timestamps_s"]) == len(body["x_mm"]) == len(body["z_mm"]) == len(body["force_n"]) == n_frames
        assert min(body["force_n"]) >= 0 and len(body["navel_mm"]) == 3
        bands = body["pressure_bands"]
        assert [b["band"] for b in bands] == ["light", "medium", "deep"]
        assert bands[0]["low"] < bands[1]["low"] < bands[2]["low"] and bands[2]["high"] is None
    assert fake_client.get("/sessions/FAKE-007/path", params={"finger": "thumb"}).status_code == 422


def test_fake_mesh_is_consistent(fake_client):
    r = fake_client.get("/model/mesh")
    assert r.status_code == 200
    body = r.json()
    assert body["frame"] == "trakSTAR_mm" and body["n_faces"] == len(body["faces"]) > 1000
    assert max(max(f) for f in body["faces"]) < body["n_vertices"]
    assert body["alignment"]["estimated"] is True and len(body["navel_mm"]) == 3
    assert len(body["breast_region"]) == body["n_vertices"] and 0 < sum(body["breast_region"]) < body["n_vertices"]


def test_pad_frames_decode_to_grid(fake_client):
    import base64

    r = fake_client.get("/sessions/FAKE-012/pad_frames", params={"max_frames": 50})
    assert r.status_code == 200, r.text
    body = r.json()
    n = len(body["timestamps_s"])
    assert 10 <= n <= 50 and body["n_rows"] == 44 and body["n_cols"] == 52
    raw = base64.b64decode(body["frames_b64"])
    assert len(raw) == n * 44 * 52 and max(raw) > 0
    assert fake_client.get("/sessions/FAKE-012/pad_frames", params={"max_frames": 1}).status_code == 422


def test_sites_are_ordered(fake_client):
    r = fake_client.get("/sessions/FAKE-004/sites")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["finger"] == "both" and body["n_sites"] == len(body["sites"]) > 5
    starts = [s["t_start"] for s in body["sites"]]
    assert starts == sorted(starts) and [s["index"] for s in body["sites"]] == list(range(1, len(starts) + 1))
    assert {s["finger"] for s in body["sites"]} <= {"left", "right"}
    one = fake_client.get("/sessions/FAKE-004/sites", params={"finger": "left"}).json()
    assert all(s["finger"] == "left" for s in one["sites"]) and one["sites_per_min"] > 0


def test_report_fields(fake_client):
    r = fake_client.get("/sessions/FAKE-001/report")
    assert r.status_code == 200
    body = r.json()
    assert 0 <= body["area_palpated_pct"] <= 100
    assert body["peak_pressure"] >= body["mean_pressure"] >= 0
    assert [b["band"] for b in body["time_per_pressure_band"]] == ["light", "medium", "deep"]
    assert set(body["time_per_quadrant_s"]) == {"upper_outer", "upper_inner", "lower_outer", "lower_inner"}
    assert {c["lump_id"] for c in body["lump_contacts"]} == {"L1", "L2", "L3"}
    assert sum(body["time_per_quadrant_s"].values()) <= body["duration_s"] + 1e-6


def test_pressure_bands_config(fake_client, real_client):
    for c in (fake_client, real_client):
        body = c.get("/config/pressure_bands").json()
        assert body["units"] == "N" and body["provisional"] is True
        assert [b["band"] for b in body["bands"]] == ["light", "medium", "deep"]


def test_features_and_groups(fake_client):
    f = fake_client.get("/analysis/features").json()
    assert f["n"] == 14 and len(f["features"]) == 14 and "area_palpated_pct" in f["feature_names"]
    g = fake_client.get("/analysis/groups", params={"by": "experience_level"}).json()
    assert g["by"] == "experience_level" and sum(x["n"] for x in g["groups"]) == 14
    assert all(set(x["means"]) == set(f["feature_names"]) for x in g["groups"])
    assert fake_client.get("/analysis/groups", params={"by": "date"}).status_code == 422


def test_fake_ids_are_stable():
    assert fake.fake_ids()[0] == "FAKE-001" and fake.fake_ids()[-1] == "FAKE-014"


def test_patterns_endpoint(fake_client):
    r = fake_client.get("/sessions/FAKE-004/patterns")
    assert r.status_code == 200
    body = r.json()
    assert body["session_id"] == "FAKE-004" and body["source"] in ("contact", "motion")
    assert [p["name"] for p in body["phases"]] == ["early", "middle", "late"]
    tm = body["transitions"]
    assert len(tm["regions"]) == 13 and len(tm["counts"]) == 13 and 0 <= tm["transition_entropy_norm"] <= 1
    assert body["overall"]["pattern"]["label"] in ("strip", "circular", "radial", "mixed", "too short")
    assert "saslow2004" in body["references"]
    assert fake_client.get("/sessions/NOPE/patterns").status_code == 404


def test_path_images_endpoint(fake_client):
    r = fake_client.get("/sessions/FAKE-004/path_images", params={"size": 32})
    assert r.status_code == 200
    body = r.json()
    assert set(body["views"]) == {"top", "front", "side"} and body["size"] == 32
    import base64

    assert base64.b64decode(body["views"]["top"])[:4] == b"\x89PNG"


def test_similarity_endpoint(fake_client):
    r = fake_client.get("/analysis/similarity")
    assert r.status_code == 200
    body = r.json()
    assert len(body["session_ids"]) == 14
    assert set(body["methods"]) == {"motif", "shape", "path", "sequence"}
    d = body["methods"]["path"]["distances"]
    assert len(d) == 14 and all(len(row) == 14 for row in d)
    assert body["motifs"]["embedding"]["method"] == "pca"
    assert set(body["motifs"]["histograms"]) == set(body["session_ids"])


def test_videos_in_fake_mode(fake_client):
    assert fake_client.get("/videos").json() == {"videos": []}
    assert fake_client.put("/sessions/FAKE-001/video", json={"video_file": "x.mp4"}).status_code == 501
