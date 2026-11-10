import pytest
from fastapi.testclient import TestClient

from api import store
from api.index import app
from tests.helpers import make_samples, write_raw_csv


@pytest.fixture
def client(tmp_path, monkeypatch):
    # 3 s of waiting, 4 s of pressing on the posZ breast, 3 s of waiting
    force = [0.02] * 30 + [0.5] * 40 + [0.02] * 30
    write_raw_csv(tmp_path / "P01_1.csv", make_samples([(0, 100)] * 100, force))
    (tmp_path / "participants.csv").write_text("participant_id,experience_level\nP01,senior\n")
    monkeypatch.setenv("PALPATION_DATA", str(tmp_path))
    store.reset()
    yield TestClient(app)
    store.reset()


def test_dataset_lists_exams_and_geometry(client):
    data = client.get("/api/py/dataset").json()
    assert data["exams"] == [{"id": "P01_1", "participant": "P01", "level": "senior",
                              "mode": "patient", "durationS": 9.9}]
    assert len(data["breasts"]) == 2 and len(data["lumps"]) == 3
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
