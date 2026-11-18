"""The API with the real study data, in both editions."""

import io as pyio

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.core import STUDY_FOLDER, config, io

pytestmark = pytest.mark.skipif(not (STUDY_FOLDER / config.VERSIONS_PARENT).is_dir(),
                                reason="the study data is not in the desktop app's data/real on this computer")
RAW = STUDY_FOLDER / config.VERSIONS_PARENT / "raw data"
ALL_VERSIONS = set(io.available_versions(STUDY_FOLDER)) == set(config.VERSIONS)


@pytest.fixture(scope="module")
def full():
    client = TestClient(create_app("full"), raise_server_exceptions=False)
    assert client.post("/api/study").status_code == 200
    return client


@pytest.fixture(scope="module")
def team():
    client = TestClient(create_app("team"), raise_server_exceptions=False)
    client.post("/api/study")
    return client


def test_nothing_loaded_gives_friendly_error():
    client = TestClient(create_app("full"))
    assert client.get("/api/status").json() == {"loaded": False, "edition": "full", "version": "raw"}
    r = client.get("/api/dataset")
    assert r.status_code == 400 and "No data is loaded" in r.json()["message"] and r.json()["hint"]


def test_study_data_lists_everything(full):
    d = full.get("/api/dataset").json()
    assert d["edition"] == "full" and d["version"] == "raw" and len(d["exams"]) == 14
    assert d["exams"][0]["id"] == "ID002" and d["exams"][0]["title"] == "ID002"
    assert sum(e["hasPad"] for e in d["exams"]) == 5
    assert d["hasLumps"] is False and d["lumps"] == []
    assert {v["key"] for v in d["versions"]} == {"raw", "hff", "maf"}
    assert len(d["grid"]["anyBreast"]) == d["grid"]["nx"] * d["grid"]["nz"]
    assert d["settings"]["forceUnit"] == "N"


def test_exam_payload_matches_the_metrics(full):
    e = full.get("/api/exams/ID014").json()
    n = len(e["samples"]["t"])
    assert n > 2500 and all(len(v) == n for v in e["samples"].values())
    assert e["metrics"]["coverage_total_pct"] > 80 and e["metrics"]["peak_force"] <= config.FORCE_SPIKE_N
    assert e["tips"] and e["phases"][0]["label"].endswith("breast") and e["hasPad"]
    touched = sum(1 for v in e["dwell"] if v > 0)
    assert touched == sum(1 for v in e["firstTouch"] if v >= 0)
    trimmed = full.get("/api/exams/ID014?trim=true").json()
    assert trimmed["duration"] < e["duration"]


def test_unknown_exam_is_a_message_not_a_crash(full):
    r = full.get("/api/exams/NOPE")
    assert r.status_code == 400 and "no examination called" in r.json()["message"]


def test_surface_and_report(full):
    s = full.get("/api/surface").json()
    assert len(s["height"]) == s["nx"] * s["nz"]
    r = full.get("/api/exams/ID014/report.pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


def test_teaching_routes_without_experience_labels(full):
    t = full.get("/api/teaching/table").json()
    assert len(t["rows"]) == 14
    assert full.get("/api/teaching/reference").json() is None       # nobody is labelled senior yet
    events = full.get("/api/teaching/exams/ID014/events").json()
    assert events[0]["label"] == "First touch" and events[0]["time"] > 5


def test_team_edition_has_no_teaching_routes(team):
    assert team.get("/api/dataset").json()["edition"] == "team"
    assert team.get("/api/exams/ID002").status_code == 200
    for path in ("/api/teaching/table", "/api/teaching/reference", "/api/teaching/notes/ID002"):
        assert team.get(path).status_code == 404
    assert team.get("/api/exams/ID002/report.pdf").content[:4] == b"%PDF"


def test_pad_bytes_line_up_with_samples(team):
    d = team.get("/api/dataset").json()
    exam = team.get("/api/exams/ID014?trim=true").json()
    assert (d["pad"]["rows"], d["pad"]["cols"]) == (44, 52)
    r = team.get("/api/exams/ID014/pad?trim=true")
    assert r.status_code == 200 and len(r.content) == len(exam["samples"]["t"]) * 44 * 52
    assert max(r.content) > 100                              # strong presses reach the top of the scale


def test_exam_without_pad_gives_friendly_error(team):
    assert team.get("/api/exams/ID002").json()["hasPad"] is False
    r = team.get("/api/exams/ID002/pad")
    assert r.status_code == 400 and "no pressure-pad data" in r.json()["message"]


def test_unknown_version_is_refused(team):
    r = team.post("/api/version?version=nonsense")
    assert r.status_code == 400 and "not one of the data versions" in r.json()["message"]


@pytest.mark.skipif(not ALL_VERSIONS, reason="the filtered versions are not on this computer")
def test_switching_version():
    client = TestClient(create_app("team"), raise_server_exceptions=False)
    client.post("/api/study")
    maf = client.post("/api/version?version=maf").json()
    assert maf["version"] == "maf" and all(e["hasPad"] for e in maf["exams"])
    hff = client.post("/api/version?version=hff").json()
    assert len(hff["exams"]) == 6 and len(hff["problems"]) == 10
    assert client.post("/api/version?version=raw").json()["version"] == "raw"


def test_upload_single_file_bad_file_and_notes():
    client = TestClient(create_app("full"), raise_server_exceptions=False)
    csv = next(RAW.glob("ID007*.csv")).read_bytes()
    r = client.post("/api/upload", files=[("files", ("../../ID007 09-09-2021 12-36.csv", pyio.BytesIO(csv), "text/csv"))])
    assert r.status_code == 200 and [e["id"] for e in r.json()["exams"]] == ["ID007"]
    assert client.put("/api/teaching/notes/ID007", json={"text": "press deeper"}).status_code == 200
    assert client.get("/api/teaching/notes/ID007").json() == {"text": "press deeper"}

    bad = client.post("/api/upload", files=[("files", ("ID099.csv", pyio.BytesIO(b"a,b\n1,2\n"), "text/csv"))])
    assert bad.status_code == 400 and bad.json()["message"]
    assert client.get("/api/exams/ID007").status_code == 200            # earlier data still loaded

    none = client.post("/api/upload", files=[("files", ("notes.txt", pyio.BytesIO(b"hi"), "text/plain"))])
    assert none.status_code == 400 and "No CSV files" in none.json()["message"]
