import numpy as np

from api import processing as baseline
from tests.test_models import _session


def test_finger_force_clips_glitches():
    s = _session(n=6, with_pad=False, finger_forces=np.array([[1, 0], [2, 0], [150, 0], [3, 0], [-1, 0], [9999, 0]], dtype=float))
    f = baseline.finger_force(s, 0)
    assert f.tolist() == [1, 2, 2, 3, 0, 0]


def test_pressure_rise_is_nonnegative_and_offset_free():
    s = _session(n=4)
    rise = baseline.pressure_rise(s)
    assert rise.shape == (4, 2288) and rise.min() >= 0 and rise.max() == 0.0


def test_pressure_band_edges():
    assert baseline.pressure_band(0.1) is None
    assert baseline.pressure_band(0.5) == "light"
    assert baseline.pressure_band(2.0) == "medium"
    assert baseline.pressure_band(10.0) == "deep"


def test_strokes_and_sites_segmentation():
    n = 60
    forces = np.zeros((n, 2))
    forces[5:15, 1] = 2.0  # press 1
    forces[16:20, 1] = 1.0  # 1-frame gap (0.08 s) -> bridged into press 1
    forces[40:50, 1] = 3.5  # press 2, elsewhere
    pos = np.zeros((n, 2, 3))
    pos[:, 1, 0] = np.where(np.arange(n) < 30, 0.0, 80.0)  # far apart in x
    s = _session(n=n, with_pad=False, finger_forces=forces, finger_positions=pos)
    assert baseline.strokes(s, 1) == [(5, 19), (40, 49)]
    sites = baseline.palpation_sites(s, 1)
    assert [x["index"] for x in sites] == [1, 2]
    assert sites[0]["band"] == "medium" and sites[1]["band"] == "deep"
    assert sites[0]["x_mm"] == 0.0 and sites[1]["x_mm"] == 80.0
    assert baseline.strokes(s, 0) == [] and baseline.palpation_sites(s, 0) == []


def test_position_noise_is_masked_and_cleaned():
    n = 8
    pos = np.zeros((n, 2, 3))
    pos[:, 1, 0] = [10, 11, 500, 12, 13, -400, 14, 15]  # two noise frames on the right finger
    pos[0, 0, 1] = 350  # leading noise frame on the left finger
    forces = np.zeros((n, 2))
    forces[:, 1] = 2.0
    s = _session(n=n, with_pad=False, finger_positions=pos, finger_forces=forces)
    assert baseline.valid_position_mask(s, 1).tolist() == [True, True, False, True, True, False, True, True]
    cleaned, n_bad = baseline.clean_positions(s, 1)
    assert n_bad == 2 and cleaned[:, 0].tolist() == [10, 11, 11, 12, 13, 13, 14, 15]
    left, n_left = baseline.clean_positions(s, 0)
    assert n_left == 1 and left[0, 1] == 0.0  # leading frame takes the first valid position
    f = baseline.finger_force(s, 1)
    assert f[2] == 0.0 and f[5] == 0.0 and f[0] == 2.0  # noise frames carry no contact
    assert baseline.finger_force(s, 1, mask_invalid_positions=False)[2] == 2.0


def test_pad_summaries():
    s = _session(n=4)
    assert baseline.pad_total(s).shape == (4,)
    mean, peak = baseline.pressure_map(s)
    assert mean.shape == peak.shape == (2288,)
    assert baseline.coverage(s).shape == (2288,) and baseline.coverage(s).max() == 0.0
