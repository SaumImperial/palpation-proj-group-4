import json

import pytest

from api import loader
from api.errors import DataError
from tests.helpers import make_samples, write_raw_csv


def test_single_recording_uses_our_column_names(tmp_path):
    write_raw_csv(tmp_path / "ABC_2.csv", make_samples([(0, 100)] * 10))
    df = loader.load_recording(tmp_path / "ABC_2.csv")
    assert list(df.columns) == ["t", "x1", "y1", "z1", "f1", "x2", "y2", "z2", "f2"]
    assert len(df) == 10


def test_folder_without_extra_files(tmp_path):
    write_raw_csv(tmp_path / "ABC_2.csv", make_samples([(0, 100)] * 10))
    data = loader.load_dataset(tmp_path)
    exam = data.exams[0]
    assert (exam.exam_id, exam.exam_number, exam.mode, exam.level) == ("ABC_2", 2, "teaching", "unknown")
    assert len(data.geometry.breasts) == 2 and data.surface is None


def test_folder_with_participants_and_geometry(tmp_path):
    (tmp_path / "recordings").mkdir()
    write_raw_csv(tmp_path / "recordings" / "P01_1.csv", make_samples([(0, 100)] * 10))
    (tmp_path / "participants.csv").write_text("participant_id,experience_level\nP01,Senior\n")
    geometry = {"breasts": {"posZ": {"centre_x": 0, "centre_z": 100, "radius": 50}}, "lumps": []}
    (tmp_path / "geometry.json").write_text(json.dumps(geometry))
    data = loader.load_dataset(tmp_path)
    assert data.exam("P01_1").level == "senior"
    assert list(data.geometry.breasts) == ["posZ"]


def test_missing_folder_gives_clear_error(tmp_path):
    with pytest.raises(DataError) as err:
        loader.load_dataset(tmp_path / "nope")
    assert "could not be found" in err.value.message and err.value.hint


def test_empty_folder_gives_clear_error(tmp_path):
    with pytest.raises(DataError, match="No recording CSV"):
        loader.load_dataset(tmp_path)


def test_missing_column_is_named(tmp_path):
    bad = make_samples([(0, 100)] * 10).drop(columns=["f2"])
    write_raw_csv(tmp_path / "bad.csv", bad)
    with pytest.raises(DataError, match="Force2"):
        loader.load_recording(tmp_path / "bad.csv")


def test_bad_file_is_skipped_and_reported(tmp_path):
    write_raw_csv(tmp_path / "good_1.csv", make_samples([(0, 100)] * 10))
    (tmp_path / "junk.csv").write_text("this is not, a recording\n1,2\n")
    (tmp_path / "empty.csv").write_text("")
    data = loader.load_dataset(tmp_path)
    assert [e.exam_id for e in data.exams] == ["good_1"]
    assert len(data.problems) == 2


def test_text_in_number_columns_is_dropped(tmp_path):
    s = make_samples([(0, 100)] * 10).astype(object)
    s.loc[3, "x1"] = "oops"
    write_raw_csv(tmp_path / "a.csv", s)
    assert len(loader.load_recording(tmp_path / "a.csv")) == 9
