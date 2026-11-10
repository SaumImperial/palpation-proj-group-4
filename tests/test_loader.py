import json

import numpy as np
import pytest

from api import loader
from api.errors import DataError
from api.model import PadRecording
from tests.helpers import make_pad, make_samples, save_pad, write_raw_csv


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


def test_pad_is_optional_and_found_by_name(tmp_path):
    write_raw_csv(tmp_path / "A_1.csv", make_samples([(0, 100)] * 10))
    write_raw_csv(tmp_path / "B_1.csv", make_samples([(0, 100)] * 10))
    (tmp_path / "pressure_pad").mkdir()
    save_pad(tmp_path / "pressure_pad" / "A_1_pad.npz", make_pad(10)[0])
    data = loader.load_dataset(tmp_path)
    assert data.exam("A_1").pad_path.name == "A_1_pad.npz"
    assert data.exam("B_1").pad_path is None


def test_pad_loads_with_the_right_shape(tmp_path):
    pad, layout = make_pad(10)
    save_pad(tmp_path / "p.npz", pad)
    loaded = loader.load_pad(tmp_path / "p.npz", layout)
    assert loaded.frames.shape == (10, 6, 8) and loaded.n_missing == 0


def test_pad_with_wrong_sensor_count_is_explained(tmp_path):
    pad, layout = make_pad(10)
    save_pad(tmp_path / "p.npz", PadRecording(pad.time, pad.frames[:, :5, :]))
    with pytest.raises(DataError, match="5 x 8 sensors but the pad layout is 6 x 8"):
        loader.load_pad(tmp_path / "p.npz", layout)


def test_pad_missing_frames_are_counted(tmp_path):
    pad, layout = make_pad(20)
    keep = np.r_[0:8, 11:20]        # frames 8, 9 and 10 dropped
    save_pad(tmp_path / "p.npz", PadRecording(pad.time[keep], pad.frames[keep]))
    assert loader.load_pad(tmp_path / "p.npz", layout).n_missing == 3


def test_broken_pad_file_gives_clear_error(tmp_path):
    (tmp_path / "p.npz").write_text("not a pad file")
    with pytest.raises(DataError, match="could not be read"):
        loader.load_pad(tmp_path / "p.npz", make_pad(5)[1])
