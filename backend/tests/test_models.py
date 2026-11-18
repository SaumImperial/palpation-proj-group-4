from datetime import date
from pathlib import Path

import numpy as np
import pytest

from app.data.models import FINGER_NAMES, LayoutV1, Lump, Participant, Session

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample"


def _session(n=10, with_pad=True, **kw):
    args = dict(
        id="S1",
        participant=Participant("P1", "student", "novice"),
        date=date(2021, 9, 8),
        sample_rate_hz=12.0,
        readings=np.zeros((n, 2288)) if with_pad else None,
        timestamps=np.arange(n) / 12.0,
        finger_positions=np.zeros((n, 2, 3)),
        finger_orientations=np.zeros((n, 2, 4)),
        finger_forces=np.zeros((n, 2)),
    )
    args.update(kw)
    return Session(**args)


def test_participant_and_lump():
    p = Participant("P1", "clinician", "expert")
    assert (p.id, p.role, p.experience_level) == ("P1", "clinician", "expert")
    assert p == Participant("P1", "clinician", "expert")
    lump = Lump("L1", (1, 2, 3), 5)
    assert lump.position == (1.0, 2.0, 3.0) and lump.radius == 5.0
    with pytest.raises(ValueError):
        Lump("L1", (1, 2), 5)
    with pytest.raises(ValueError):
        Lump("L1", (1, 2, 3), 0)


def test_layout_v1_grid():
    layout = LayoutV1()
    assert layout.n_sensors == 2288
    assert layout.positions().shape == (2288, 3)
    assert not layout.positions().flags.writeable
    assert layout.row_col(53) == (1, 1)
    assert set(layout.neighbours(0)) == {1, 52}  # corner has 2 neighbours
    assert set(layout.neighbours(53)) == {1, 105, 52, 54}
    with pytest.raises(IndexError):
        layout.neighbours(2288)


def test_layout_v1_from_sample_csv():
    layout = LayoutV1.from_csv(SAMPLE / "layout_v1.csv")
    assert layout.n_sensors == 2288
    assert tuple(layout.positions()[53]) == (1.0, 1.0, 0.0)


def test_session_shapes_and_readonly():
    s = _session()
    assert s.n_frames == 10 and s.n_sensors == 2288 and s.has_pressure_pad
    assert s.duration_s == pytest.approx(9 / 12.0)
    assert len(FINGER_NAMES) == 2
    for arr in (s.readings, s.timestamps, s.finger_positions, s.finger_forces):
        assert not arr.flags.writeable
    with pytest.raises(ValueError):
        s.readings[0, 0] = 1.0


def test_session_without_pad():
    s = _session(with_pad=False)
    assert s.readings is None and s.n_sensors == 0 and not s.has_pressure_pad


def test_session_rejects_bad_shapes():
    with pytest.raises(ValueError):
        _session(readings=np.zeros((11, 2288)))
    with pytest.raises(ValueError):
        _session(finger_positions=np.zeros((10, 3)))
    with pytest.raises(ValueError):
        _session(timestamps=np.array([0, 2, 1], dtype=float), readings=np.zeros((3, 2288)))
    with pytest.raises(ValueError):
        _session(layout=LayoutV1(), readings=np.zeros((10, 100)))


def test_downstream_outputs_attach():
    s = _session()
    assert s.strokes is None and s.features is None
    s.set_strokes([(0, 4), (5, 9)])
    s.set_features({"area_palpated_pct": 42.0})
    assert s.strokes == ((0, 4), (5, 9))
    assert s.features["area_palpated_pct"] == 42.0
