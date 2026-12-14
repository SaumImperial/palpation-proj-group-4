"""The HTTP API, against the real app on a local port (see the api_url fixture)."""

import json
import urllib.error
import urllib.request

import pytest


def get(url, headers=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {})) as r:
        return r.status, r.headers, r.read()


def post(url, body, method="POST"):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_health(api_url):
    status, _, body = get(f"{api_url}/health")
    assert status == 200 and json.loads(body)["status"] == "ok"


def test_open_the_default_folder_and_fetch_an_examination(api_url):
    _, _, body = get(f"{api_url}/status")
    assert json.loads(body)["defaultHasData"] is True
    dataset = post(f"{api_url}/dataset/open", {})
    assert [e["id"] for e in dataset["exams"]] == ["ID201", "ID202"]
    assert dataset["estimates"], "the estimated values are sent to the browser"
    _, _, body = get(f"{api_url}/exams/ID201")
    exam = json.loads(body)
    assert exam["duration"] > 30
    assert len(exam["samples"]["t"]) == len(exam["samples"]["f1"])
    assert exam["pressList"] and len(exam["checklist"]) == 6


def test_table_has_a_row_per_examination_and_an_overall_average(api_url):
    post(f"{api_url}/dataset/open", {})
    table = json.loads(get(f"{api_url}/table")[2])
    assert len(table["rows"]) == 2
    assert table["groups"][0]["group"] == "All examinations" and table["groups"][0]["count"] == 2


def test_errors_come_back_as_a_plain_message(api_url):
    post(f"{api_url}/dataset/open", {})
    try:
        get(f"{api_url}/exams/ID999")
        raise AssertionError("expected an error")
    except urllib.error.HTTPError as err:
        body = json.loads(err.read())
        assert err.code == 400 and body["message"] and "hint" in body


def test_video_is_served_in_byte_ranges(api_url):
    post(f"{api_url}/dataset/open", {})
    info = json.loads(get(f"{api_url}/exams/ID201/video/info")[2])
    assert info == {"available": True, "offset": -5.0, "file": "ID201.mp4"}
    status, headers, body = get(f"{api_url}/exams/ID201/video", {"Range": "bytes=100-199"})
    assert status == 206 and len(body) == 100 and body[0] == 100
    assert headers["Content-Range"].endswith(f"/{256 * 40}")


def test_video_clip_and_offset_are_saved(api_url):
    from api import config

    post(f"{api_url}/dataset/open", {})
    files = json.loads(get(f"{api_url}/videos")[2])["files"]
    assert [(f["file"], f["usedBy"]) for f in files] == [("ID201.mp4", ["ID201"])]
    # an offset lined up in the app is written to videos.csv
    assert post(f"{api_url}/exams/ID201/video", {"offset": -7.5}, "PUT") == {"available": True, "offset": -7.5, "file": "ID201.mp4"}
    assert "ID201,ID201.mp4,-7.5" in (config.DATA_DIR / "videos.csv").read_text()
    # a clip chosen for an examination without one
    assert post(f"{api_url}/exams/ID202/video", {"file": "ID201.mp4", "offset": 2}, "PUT")["available"] is True
    assert json.loads(get(f"{api_url}/videos")[2])["files"][0]["usedBy"] == ["ID201", "ID202"]
    assert "ID202,ID201.mp4,2" in (config.DATA_DIR / "videos.csv").read_text()
    with pytest.raises(urllib.error.HTTPError) as err:
        post(f"{api_url}/exams/ID202/video", {"file": "missing.mp4", "offset": 0}, "PUT")
    assert err.value.code == 400
    post(f"{api_url}/exams/ID201/video", {"offset": -5.0}, "PUT")      # as the fixture had it, for the other tests


def test_path_and_ml_routes_answer(api_url):
    post(f"{api_url}/dataset/open", {})
    _, _, body = get(f"{api_url}/analysis/ideal-path")
    assert len(json.loads(body)["x"]) > 10
    for route in ("learned-route", "skill", "transcript-check"):
        status, _, _ = get(f"{api_url}/analysis/{route}")
        assert status == 200
    _, _, study = get(f"{api_url}/planner/study")
    plan = post(f"{api_url}/planner/plan", {"breasts": json.loads(study), "method": "ideal"})
    assert plan["coverage_pct"] > 80
    drawn = post(f"{api_url}/planner/score", {"breasts": json.loads(study), "strokes": [{"x": plan["x"][:40], "z": plan["z"][:40]}]})
    assert drawn["strokes"] == 1 and 0 < drawn["coverage_pct"] < 100
