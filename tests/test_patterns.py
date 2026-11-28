"""Module C: the search-pattern analysis (analysis/patterns.py) on synthetic recordings."""

import json
import urllib.request

import numpy as np

from api.analysis import patterns
from api.data import io
from api.processing import process

from .conftest import REST_S, make_recording, write_csv
from .test_api import post


def _analyse(folder, rows):
    write_csv(folder / "raw data" / "ID301.csv", rows)
    d = io.load_dataset(folder, "raw")
    return patterns.analyse(process(d.exams[0], d.geometry), d.geometry)


def _circling(seconds=50.0):
    """The left finger presses steadily while circling the right breast's middle (x=16, z=-112)."""
    rows = make_recording(seconds)
    t = rows[:, 0]
    a = 2 * np.pi * (t - REST_S) / 10.0                   # one lap every 10 s
    rows[:, 1] = 16 + 45 * np.sin(a)
    rows[:, 3] = -112 + 45 * np.cos(a)
    rows[:, 8] = np.where(t >= REST_S, 1.0, 0.0)
    return rows


def test_rows_across_the_breast_are_a_strip_pattern(tmp_path):
    result = _analyse(tmp_path, make_recording(40))
    assert result["source"] == "contact"
    assert result["overall"]["pattern"]["label"] == "strip"
    assert result["overall"]["breast"] == "negZ"
    assert [p["name"] for p in result["phases"]] == ["early", "middle", "late"]


def test_circling_the_breast_is_a_circular_pattern(tmp_path):
    result = _analyse(tmp_path, _circling())
    h = result["overall"]["heading"]
    assert result["overall"]["pattern"]["label"] == "circular"
    assert h["tangentialShare"] > 0.8 and h["rotationConsistency"] > 0.9
    # a circle of 45 mm round the middle passes through all four quadrants, again and again
    kinds = {v["region"].split(":")[1] for v in result["visits"] if v["region"] != patterns.PERIPHERY}
    assert kinds == {"upper_outer", "upper_inner", "lower_outer", "lower_inner"}
    assert result["overall"]["sequence"]["revisits"] > 10


def test_transitions_count_moves_between_regions():
    visits = [{"region": r} for r in ("a", "b", "a", "b", "c")]
    tm = patterns.transitions(visits, ["a", "b", "c"])
    assert tm["counts"] == [[0, 2, 0], [1, 0, 1], [0, 0, 0]]
    assert tm["nTransitions"] == 4
    assert 0 < tm["transitionEntropyNorm"] < 1


def test_patterns_and_path_images_endpoints(api_url):
    exam = post(f"{api_url}/dataset/open", {})["exams"][0]["id"]
    with urllib.request.urlopen(f"{api_url}/exams/{exam}/patterns") as r:
        result = json.load(r)
    assert result["overall"]["pattern"]["label"] in ("strip", "circular", "radial", "mixed")
    with urllib.request.urlopen(f"{api_url}/exams/{exam}/path-images?size=32") as r:
        images = json.load(r)
    assert set(images["views"]) == {"top", "front", "side"} and images["size"] == 32
