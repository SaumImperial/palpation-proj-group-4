import numpy as np

from app.processing import baseline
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


def test_pad_summaries():
    s = _session(n=4)
    assert baseline.pad_total(s).shape == (4,)
    mean, peak = baseline.pressure_map(s)
    assert mean.shape == peak.shape == (2288,)
    assert baseline.coverage(s).shape == (2288,) and baseline.coverage(s).max() == 0.0
