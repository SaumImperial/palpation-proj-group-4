"""Module C: motion motifs and similarity between examinations (ml/similarity.py)."""

import json
import urllib.request

import numpy as np

from api.ml import similarity as ml
from api.store import Store

from .conftest import make_recording, write_csv
from .test_api import post


def test_time_warping_ignores_speed_but_not_shape():
    line = np.stack([np.linspace(0, 100, 50), np.zeros(50)], axis=1)
    slow = np.stack([np.linspace(0, 100, 80), np.zeros(80)], axis=1)
    other = np.stack([np.zeros(50), np.linspace(0, 100, 50)], axis=1)
    assert ml.dtw(line, slow) < 1.0 < ml.dtw(line, other)


def test_silhouette_is_high_for_well_separated_groups():
    points = np.array([[0.0], [0.1], [0.2], [10.0], [10.1], [10.2]])
    D = np.abs(points - points.T)
    assert ml.silhouette(D, np.array([0, 0, 0, 1, 1, 1])) > 0.9
    assert ml.silhouette(D, np.array([0, 1, 0, 1, 0, 1])) < 0


def test_similarity_over_a_small_dataset(tmp_path):
    for i in range(4):
        write_csv(tmp_path / "raw data" / f"ID40{i}.csv", make_recording(40 + 5 * i, seed=i))
    store = Store()
    store.open(tmp_path, "raw")
    result = store.similarity()
    assert result["ids"] == ["ID400", "ID401", "ID402", "ID403"]
    assert result["motifs"]["nWindows"] > 10 and result["motifs"]["k"] >= 3
    assert set(result["methods"]) == {"motif", "shape", "path", "sequence"}
    for m in result["methods"].values():
        assert len(m["nearest"]["ID400"]) == 3 and np.allclose(np.diag(m["distances"]), 0)


def test_similarity_endpoint(api_url):
    post(f"{api_url}/dataset/open", {})
    with urllib.request.urlopen(f"{api_url}/analysis/similarity") as r:
        result = json.load(r)
    assert len(result["ids"]) == 2 and "path" in result["methods"]
