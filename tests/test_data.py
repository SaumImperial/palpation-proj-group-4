"""Module A: reading recordings and the optional files in the data folder."""

import numpy as np

from api.data import io
from api.data.models import Geometry

from .conftest import REST_S, RATE_HZ, make_recording, write_csv


def test_subject_id_from_file_name():
    assert io.subject_id("ID003_ 08-09-2021 13-55.csv") == "ID003"
    assert io.subject_id("ID014_filtered_MAF_pos3.csv") == "ID014"
    assert io.subject_id("test10.csv") is None


def test_load_recording_reads_the_lab_columns(tmp_path, recording):
    df = io.load_recording(write_csv(tmp_path / "ID001.csv", recording))
    assert len(df) == len(recording)
    assert {"t", "x1", "y1", "z1", "f1", "x2", "y2", "z2", "f2"} <= set(df.columns)
    assert df["t"].is_monotonic_increasing
    assert np.allclose(df["z1"], recording[:, 3])


def test_rounded_filtered_copy_gets_exact_times_back_from_the_raw_file(tmp_path, recording):
    raw = write_csv(tmp_path / "raw.csv", recording)
    rounded = write_csv(tmp_path / "ID001_filtered.csv", recording[int(REST_S * RATE_HZ):], rounded=True)
    notes = []
    df = io.load_recording(rounded, raw_path=raw, notes=notes)
    expected = recording[int(REST_S * RATE_HZ):, 0]
    assert len(df) == len(expected)                       # no rows lost to repeated time stamps
    assert np.allclose(df["t"], expected)
    assert notes and "taken from 'raw.csv'" in notes[0]


def test_rounded_copy_without_raw_file_spreads_repeated_times(tmp_path, recording):
    rounded = write_csv(tmp_path / "ID001_filtered.csv", recording, rounded=True)
    df = io.load_recording(rounded)
    assert not df["t"].duplicated().any()
    assert len(df) > 0.9 * len(recording)


def test_dataset_loads_versions_and_skips_files_that_are_not_recordings(data_folder):
    (data_folder / "raw data" / "notes.csv").write_text("not a recording")
    d = io.load_dataset(data_folder, "raw")
    assert [e.exam_id for e in d.exams] == ["ID101", "ID102"]
    assert any("notes.csv" in p for p in d.problems)
    assert set(io.available_versions(data_folder)) >= {"raw", "hff"}
    hff = io.load_dataset(data_folder, "hff")
    assert [e.exam_id for e in hff.exams] == ["ID101"] and hff.notes   # repaired from the raw file


def test_todo_placeholders_mean_not_known_yet(data_folder):
    d = io.load_dataset(data_folder, "raw")
    levels = {e.exam_id: e.participant.experience_level for e in d.exams}
    assert levels == {"ID101": "senior", "ID102": "unknown"}
    g = Geometry.from_dict({"breasts": {"negZ": {"centre_x": "TODO", "centre_z": "TODO", "radius": "TODO"}},
                            "lumps": [{"lump_id": 1, "breast": "negZ", "x": "TODO", "z": 0, "diameter_mm": 10}]})
    assert "breasts" in g.estimated and g.lumps == ()       # falls back to the estimate, unfinished lump ignored
