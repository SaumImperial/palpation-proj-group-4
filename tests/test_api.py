import json

import pytest
from fastapi.testclient import TestClient

from api import store
from api.index import app
from tests.helpers import make_pad, make_samples, save_pad, write_raw_csv


@pytest.fixture
def client(tmp_path, monkeypatch):
    # 3 s of waiting, 4 s of pressing on the posZ breast, 3 s of waiting
    force = [0.02] * 30 + [0.5] * 40 + [0.02] * 30
    write_raw_csv(tmp_path / "P01_1.csv", make_samples([(0, 100)] * 100, force))
    (tmp_path / "participants.csv").write_text("participant_id,experience_level\nP01,senior\n")
    # a second exam with a small pad pressed at the same time as the finger
    write_raw_csv(tmp_path / "P02_1.csv", make_samples([(0, 100)] * 100, force))
    pad, layout = make_pad(100, press_frames=range(30, 70))
    save_pad(tmp_path / "P02_1_pad.npz", pad)
    geometry = {"breasts": {"posZ": {"centre_x": 0, "centre_z": 100, "radius": 50}},
                "pressure_pad": {"rows": layout.rows, "cols": layout.cols, "pitch_mm": layout.pitch_mm,
                                 "x_of_row0": layout.x0, "z_of_col0": layout.z0}}
    (tmp_path / "geometry.json").write_text(json.dumps(geometry))
    monkeypatch.setenv("PALPATION_DATA", str(tmp_path))
    store.reset()
    yield TestClient(app)
    store.reset()


def test_dataset_lists_exams_and_geometry(client):
    data = client.get("/api/py/dataset").json()
    assert data["exams"][0] == {"id": "P01_1", "participant": "P01", "level": "senior",
                                "mode": "patient", "durationS": 9.9, "hasPad": False}
    assert data["exams"][1]["hasPad"] is True
    assert len(data["breasts"]) == 1 and data["pad"]["rows"] == 6
    assert data["hasSurface"] is False


def test_exam_gives_samples_for_both_hands(client):
    exam = client.get("/api/py/exams/P01_1").json()
    assert len(exam["t"]) == 100 and exam["t"][0] == 0
    assert set(exam["hands"]) == {"1", "2"}
    assert sum(exam["hands"]["1"]["contact"]) == 40 and not any(exam["hands"]["2"]["contact"])
    assert [p["breast"] for p in exam["phases"]] == ["posZ"]
    assert len(exam["presses"]) == 1


def test_trim_shortens_the_exam(client):
    exam = client.get("/api/py/exams/P01_1?trim=true").json()
    assert exam["trimmed"] is True and exam["durationS"] == pytest.approx(5.9, abs=0.11)


def test_unknown_exam_is_a_clear_404(client):
    r = client.get("/api/py/exams/nope")
    assert r.status_code == 404 and "nope" in r.json()["message"] and r.json()["hint"]


def test_missing_surface_is_a_404(client):
    assert client.get("/api/py/surface").status_code == 404


def test_missing_data_folder_is_a_clear_error(client, monkeypatch, tmp_path):
    monkeypatch.setenv("PALPATION_DATA", str(tmp_path / "gone"))
    store.reset()
    r = client.get("/api/py/dataset")
    assert r.status_code == 400 and "could not be found" in r.json()["message"]


def test_settings(client):
    assert client.get("/api/py/settings").json()["contactForce"] == 0.08


def test_pad_maps(client):
    pad = client.get("/api/py/exams/P02_1/pad").json()
    assert pad["frames"] == 100 and pad["missingFrames"] == 0
    assert pad["peakMap"][2][3] == 40 and pad["contactMap"][2][3] == pytest.approx(4.0, abs=0.21)
    assert sum(pad["contact"]) >= 38


def test_pad_frames_are_one_byte_per_sensor(client):
    r = client.get("/api/py/exams/P02_1/pad/frames")
    assert r.status_code == 200 and len(r.content) == 100 * 6 * 8
    assert max(r.content) == 40


def test_exam_without_pad_is_a_404(client):
    r = client.get("/api/py/exams/P01_1/pad")
    assert r.status_code == 404 and "no pressure pad file" in r.json()["message"]
