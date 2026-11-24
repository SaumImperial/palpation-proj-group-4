"""The API with the real study data."""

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
def api():
    client = TestClient(create_app(), raise_server_exceptions=False)
    assert client.post("/api/study").status_code == 200
    return client


def test_nothing_loaded_gives_friendly_error():
    client = TestClient(create_app())
    assert client.get("/api/status").json() == {"loaded": False, "version": "raw"}
    r = client.get("/api/dataset")
    assert r.status_code == 400 and "No data is loaded" in r.json()["message"] and r.json()["hint"]


def test_study_data_lists_everything(api):
    d = api.get("/api/dataset").json()
    assert d["version"] == "raw" and len(d["exams"]) == 14
    assert d["exams"][0]["id"] == "ID002" and d["exams"][0]["title"] == "ID002"
    assert sum(e["hasPad"] for e in d["exams"]) == 5
    assert d["hasLumps"] is False and d["lumps"] == []
    assert {v["key"] for v in d["versions"]} == {"raw", "hff", "maf"}
    assert len(d["grid"]["anyBreast"]) == d["grid"]["nx"] * d["grid"]["nz"]
    assert d["settings"]["forceUnit"] == "N"


def test_exam_payload_matches_the_metrics(api):
    e = api.get("/api/exams/ID014").json()
    n = len(e["samples"]["t"])
    assert n > 2500 and all(len(v) == n for v in e["samples"].values())
    assert e["metrics"]["coverage_total_pct"] > 80 and e["metrics"]["peak_force"] <= config.FORCE_SPIKE_N
    assert e["tips"] and e["phases"][0]["label"].endswith("breast") and e["hasPad"]
    touched = sum(1 for v in e["dwell"] if v > 0)
    assert touched == sum(1 for v in e["firstTouch"] if v >= 0)
    trimmed = api.get("/api/exams/ID014?trim=true").json()
    assert trimmed["duration"] < e["duration"]


def test_unknown_exam_is_a_message_not_a_crash(api):
    r = api.get("/api/exams/NOPE")
    assert r.status_code == 400 and "no examination called" in r.json()["message"]


def test_surface_and_report(api):
    s = api.get("/api/surface").json()
    assert len(s["height"]) == s["nx"] * s["nz"]
    r = api.get("/api/exams/ID014/report.pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


def test_teaching_routes_without_experience_labels(api):
    t = api.get("/api/teaching/table").json()
    assert len(t["rows"]) == 14
    assert api.get("/api/teaching/reference").json() is None       # nobody is labelled senior yet
    events = api.get("/api/teaching/exams/ID014/events").json()
    assert events[0]["label"] == "First touch" and events[0]["time"] > 5


def test_pdf_for_an_exam_without_pad(api):
    assert api.get("/api/exams/ID002").status_code == 200
    assert api.get("/api/exams/ID002/report.pdf").content[:4] == b"%PDF"


def test_pad_bytes_line_up_with_samples(api):
    d = api.get("/api/dataset").json()
    exam = api.get("/api/exams/ID014?trim=true").json()
    assert (d["pad"]["rows"], d["pad"]["cols"]) == (44, 52)
    r = api.get("/api/exams/ID014/pad?trim=true")
    assert r.status_code == 200 and len(r.content) == len(exam["samples"]["t"]) * 44 * 52
    assert max(r.content) > 100                              # strong presses reach the top of the scale


def test_exam_without_pad_gives_friendly_error(api):
    assert api.get("/api/exams/ID002").json()["hasPad"] is False
    r = api.get("/api/exams/ID002/pad")
    assert r.status_code == 400 and "no pressure-pad data" in r.json()["message"]


def test_unknown_version_is_refused(api):
    r = api.post("/api/version?version=nonsense")
    assert r.status_code == 400 and "not one of the data versions" in r.json()["message"]


@pytest.mark.skipif(not ALL_VERSIONS, reason="the filtered versions are not on this computer")
def test_switching_version():
    client = TestClient(create_app(), raise_server_exceptions=False)
    client.post("/api/study")
    maf = client.post("/api/version?version=maf").json()
    assert maf["version"] == "maf" and all(e["hasPad"] for e in maf["exams"])
    hff = client.post("/api/version?version=hff").json()
    assert len(hff["exams"]) == 6 and len(hff["problems"]) == 10
    assert client.post("/api/version?version=raw").json()["version"] == "raw"


def test_upload_single_file_bad_file_and_notes():
    client = TestClient(create_app(), raise_server_exceptions=False)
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


def test_exam_has_report_extras(api):
    e = api.get("/api/exams/ID005").json()
    assert len(e["checklist"]) == 6 and all({"label", "passed", "detail"} <= set(c) for c in e["checklist"])
    assert len(e["peak"]) == len(e["dwell"])
    assert e["coverageCurve"]["pct"] == sorted(e["coverageCurve"]["pct"])
    kinds = [t["kind"] for t in e["transcript"]]
    assert kinds.count("lump_reported") == 3 and all(0 <= t["time"] <= e["duration"] for t in e["transcript"])


def test_exam_without_transcript(api):
    assert api.get("/api/exams/ID014").json()["transcript"] == []


def test_styles_cover_every_exam(api):
    s = api.get("/api/analysis/styles").json()
    grouped = sum((g["members"] for g in s["groups"]), [])
    assert sorted(grouped + s["leftOut"]) == sorted(e["id"] for e in api.get("/api/dataset").json()["exams"])


def test_all_reports_zip(api):
    import zipfile
    r = api.get("/api/reports.zip")
    assert r.status_code == 200
    names = zipfile.ZipFile(pyio.BytesIO(r.content)).namelist()
    assert len(names) == 14 and all(n.endswith("_report.pdf") for n in names)
