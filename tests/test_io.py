"""Module A against the synthetic files in data/sample (real format, fake values)."""

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from api.data import io as data_io
from api.data.models import Participant, Session

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"
P = Participant("P00", "student", "novice")


def test_session_id_and_date_from_filename():
    assert data_io.session_id_from_filename("ID014.csv") == "ID014"
    assert data_io.session_id_from_filename("ID099_ 01-02-2020 10-30.csv") == "ID099"
    assert data_io.session_id_from_filename("ID007 09-09-2021 12-36.csv") == "ID007"
    assert data_io.date_from_filename("ID099_ 01-02-2020 10-30.csv") == date(2020, 2, 1)
    assert data_io.date_from_filename("ID014.csv") is None
    assert data_io.session_id_from_filename("my recording (2).csv") == "MY_RECORDING_2"


def test_parse_tracker_only_sample():
    s = data_io.parse_session(SAMPLE / "sample_session_tracker_only.csv", P, date=date(2020, 2, 1))
    assert isinstance(s, Session)
    assert s.n_frames == 24 and s.readings is None and s.n_sensors == 0
    assert s.finger_positions.shape == (24, 2, 3)
    assert s.finger_orientations.shape == (24, 2, 4)
    assert s.finger_forces.shape == (24, 2)
    assert s.sample_rate_hz == pytest.approx(12.0, rel=0.05)
    assert data_io.validate(s) is s


def test_parse_with_pad_sample():
    s = data_io.parse_session(SAMPLE / "sample_session_with_pad.csv", P, session_id="SAMPLE-B")
    assert s.id == "SAMPLE-B" and s.date is None
    assert s.readings.shape == (12, 2288) and s.has_pressure_pad
    assert s.layout is not None and s.layout.n_sensors == 2288
    assert np.isfinite(s.readings).all()
    data_io.validate(s)


def test_parse_rejects_bad_column_count(tmp_path):
    bad = tmp_path / "ID099.csv"
    bad.write_text("0,1,2,3\n0.1,1,2,3\n")
    with pytest.raises(ValueError, match="columns"):
        data_io.parse_session(bad, P)
    with pytest.raises(FileNotFoundError):
        data_io.parse_session(tmp_path / "missing.csv", P)


def test_validate_catches_bad_timestamps():
    s = data_io.parse_session(SAMPLE / "sample_session_tracker_only.csv", P, session_id="X")
    broken = Session(
        id="X", participant=P, date=None, sample_rate_hz=12.0, readings=None,
        timestamps=np.concatenate([s.timestamps[:12], s.timestamps[12:] + 10.0]),
        finger_positions=s.finger_positions, finger_orientations=s.finger_orientations, finger_forces=s.finger_forces,
    )
    with pytest.raises(ValueError, match="gap"):
        data_io.validate(broken)


def test_load_metadata_sample_and_errors(tmp_path):
    meta = data_io.load_metadata(SAMPLE / "metadata.csv")
    assert list(meta.index) == ["SAMPLE-A", "SAMPLE-B"]
    assert meta.loc["SAMPLE-A", "date"] == date(2021, 9, 8)
    bad = tmp_path / "m.csv"
    bad.write_text("session_id,participant_id\nS1,P1\n")
    with pytest.raises(ValueError, match="missing columns"):
        data_io.load_metadata(bad)
    bad.write_text("session_id,participant_id,role,experience_level,date,raw_file\nS1,P1,r,e,,a.csv\nS1,P1,r,e,,b.csv\n")
    with pytest.raises(ValueError, match="duplicate"):
        data_io.load_metadata(bad)


def test_load_lumps(tmp_path):
    lumps = data_io.load_lumps(SAMPLE / "lumps.csv")
    assert [l.id for l in lumps] == ["L1", "L2", "L3"] and lumps[0].radius == 8.0
    assert data_io.load_lumps(tmp_path / "missing.csv") == []
    bad = tmp_path / "lumps.csv"
    bad.write_text("id,x\nL1,1\n")
    with pytest.raises(ValueError):
        data_io.load_lumps(bad)


def test_ingest_load_list_roundtrip(tmp_path):
    processed = tmp_path / "processed"
    listing = data_io.list_sessions(SAMPLE / "metadata.csv", processed)
    assert [e["ingested"] for e in listing] == [False, False]

    s = data_io.ingest(SAMPLE / "sample_session_with_pad.csv", SAMPLE / "metadata.csv", processed)
    assert s.id == "SAMPLE-B" and s.participant.role == "clinician"
    assert (processed / "SAMPLE-B.parquet").is_file() and (processed / "SAMPLE-B.json").is_file()

    loaded = data_io.load_session("SAMPLE-B", processed)
    assert loaded.id == s.id and loaded.date == date(2021, 9, 9)
    assert loaded.n_frames == s.n_frames and loaded.n_sensors == 2288
    np.testing.assert_allclose(loaded.timestamps, s.timestamps)
    np.testing.assert_allclose(loaded.finger_forces, s.finger_forces)
    np.testing.assert_allclose(loaded.readings, s.readings, rtol=1e-6)  # pad cached as float32

    listing = data_io.list_sessions(SAMPLE / "metadata.csv", processed)
    by_id = {e["session_id"]: e for e in listing}
    assert by_id["SAMPLE-B"]["ingested"] and by_id["SAMPLE-B"]["n_frames"] == 12
    assert not by_id["SAMPLE-A"]["ingested"]
    with pytest.raises(FileNotFoundError):
        data_io.load_session("SAMPLE-A", processed)
    with pytest.raises(KeyError):
        data_io.ingest(tmp_path / "ID777.csv", SAMPLE / "metadata.csv", processed)


def test_validate_gap_tolerance_can_be_raised():
    """The lab's filtered exports drop rows around force glitches; the caller may allow larger gaps."""
    import numpy as np

    from api.data import io as data_io
    from api.data.models import Participant, Session

    t = np.arange(0, 20, 1 / 12.0)
    t = np.concatenate([t[:100], t[112:]])  # a 1 s hole
    n = len(t)
    s = Session(
        id="GAP", participant=Participant("P", "r", "l"), date=None, sample_rate_hz=12.0, readings=None,
        timestamps=t, finger_positions=np.zeros((n, 2, 3)), finger_orientations=np.tile([1.0, 0, 0, 0], (n, 2, 1)), finger_forces=np.zeros((n, 2)),
        layout=None, source_file="gap.csv",
    )
    with pytest.raises(ValueError, match="gap"):
        data_io.validate(s)
    assert data_io.validate(s, max_gap_frames=36) is s
