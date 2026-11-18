import json

import numpy as np
import pytest

from palpation import config, io
from palpation.errors import DataError
from palpation.model import PadRecording
from tests.helpers import PAD_LAYOUT, make_pad, make_samples, write_raw_csv

REAL = io.default_data_folder()
needs_real = pytest.mark.skipif(not (REAL / config.VERSIONS_PARENT).is_dir(),
                                reason="the study data is not in data/real on this computer")


def _study_folder(tmp_path, version="raw data"):
    """A tiny copy of the study's folder layout: data/Backup/<version>/IDxxx.csv."""
    folder = tmp_path / config.VERSIONS_PARENT / version
    folder.mkdir(parents=True)
    return folder


def test_columns_are_read_by_position(tmp_path):
    write_raw_csv(tmp_path / "ID901.csv", make_samples([(5, 100)] * 10, force=1.5))
    df = io.load_recording(tmp_path / "ID901.csv")
    assert list(df.columns[:5]) == ["t", "x1", "y1", "z1", "f1"]
    assert df["x1"].iloc[0] == 5 and df["z1"].iloc[0] == 100 and df["f1"].iloc[0] == 1.5
    assert df["x2"].iloc[0] == 250 and df["o11"].iloc[0] == 1.0


def test_folder_layout_and_versions(tmp_path):
    write_raw_csv(_study_folder(tmp_path, "raw data") / "ID901 08-09-2021 13-55.csv", make_samples([(0, 100)] * 10))
    write_raw_csv(_study_folder(tmp_path, "Moving average filter") / "ID901_filtered_MAF_pos3.csv",
                  make_samples([(0, 100)] * 10))
    assert io.available_versions(tmp_path) == ["raw", "maf"]
    raw = io.load_dataset(tmp_path, "raw")
    exam = raw.exams[0]
    assert (exam.exam_id, exam.version, exam.force_zeroed, exam.level) == ("ID901", "raw", False, "unknown")
    assert raw.folder == tmp_path
    maf = io.load_dataset(tmp_path / config.VERSIONS_PARENT / "Moving average filter")
    assert maf.exams[0].version == "maf" and maf.exams[0].force_zeroed


def test_single_file_knows_its_version_from_its_folder(tmp_path):
    folder = _study_folder(tmp_path, "high force filtered")
    write_raw_csv(folder / "ID902_filtered.csv", make_samples([(0, 100)] * 10))
    exam = io.load_single(folder / "ID902_filtered.csv").exams[0]
    assert exam.exam_id == "ID902" and exam.version == "hff" and exam.force_zeroed


def test_files_not_named_after_a_subject_are_skipped(tmp_path):
    write_raw_csv(tmp_path / "ID901.csv", make_samples([(0, 100)] * 10))
    write_raw_csv(tmp_path / "test10.csv", make_samples([(0, 100)] * 10))
    data = io.load_dataset(tmp_path)
    assert [e.exam_id for e in data.exams] == ["ID901"] and "test10.csv" in data.problems[0]


def test_low_precision_copy_is_refused(tmp_path):
    s = make_samples([(0, 100)] * 40)
    s["t"] = np.floor(s["t"])                                # time rounded to whole seconds
    write_raw_csv(tmp_path / "ID901_filtered.csv", s)
    with pytest.raises(DataError, match="too few digits"):
        io.load_recording(tmp_path / "ID901_filtered.csv")


def test_participants_file_adds_experience(tmp_path):
    write_raw_csv(_study_folder(tmp_path) / "ID901.csv", make_samples([(0, 100)] * 10))
    (tmp_path / "participants.csv").write_text("participant_id,experience_level\nID901,Senior\n")
    assert io.load_dataset(tmp_path).exam("ID901").level == "senior"


def test_missing_folder_gives_friendly_error(tmp_path):
    with pytest.raises(DataError) as err:
        io.load_dataset(tmp_path / "nope")
    assert "could not be found" in err.value.message and err.value.hint


def test_empty_folder_gives_friendly_error(tmp_path):
    with pytest.raises(DataError, match="No recording CSV"):
        io.load_dataset(tmp_path)


def test_short_or_broken_files_are_skipped_and_reported(tmp_path):
    write_raw_csv(tmp_path / "ID901.csv", make_samples([(0, 100)] * 10))
    (tmp_path / "ID902.csv").write_text("1,2,3\n")
    (tmp_path / "ID903.csv").write_text("")
    data = io.load_dataset(tmp_path)
    assert [e.exam_id for e in data.exams] == ["ID901"] and len(data.problems) == 2


def test_text_in_number_columns_is_dropped(tmp_path):
    write_raw_csv(tmp_path / "ID901.csv", make_samples([(0, 100)] * 10))
    lines = (tmp_path / "ID901.csv").read_text().splitlines()
    lines[3] = "oops" + lines[3][lines[3].index(","):]
    (tmp_path / "ID901.csv").write_text("\n".join(lines))
    assert len(io.load_recording(tmp_path / "ID901.csv")) == 9


def test_pad_is_read_from_the_same_csv(tmp_path):
    pad, layout = make_pad(10, press_frames=[4])
    write_raw_csv(tmp_path / "ID901.csv", make_samples([(0, 100)] * 10), pad=pad)
    write_raw_csv(tmp_path / "ID902.csv", make_samples([(0, 100)] * 10), blank_pad=True)
    write_raw_csv(tmp_path / "ID903.csv", make_samples([(0, 100)] * 10))
    data = io.load_dataset(tmp_path)
    assert data.exam("ID901").pad_path is not None
    assert data.exam("ID902").pad_path is None and data.exam("ID903").pad_path is None
    loaded = io.load_pad(data.exam("ID901").pad_path, layout)
    assert loaded.frames.shape == (10, 6, 8) and np.isclose(loaded.frames[4, 2, 3], 0.004)


def test_pad_missing_frames_are_counted(tmp_path):
    pad, layout = make_pad(20)
    keep = np.r_[0:8, 11:20]                                 # frames 8, 9 and 10 dropped
    s = make_samples([(0, 100)] * 20).iloc[keep].reset_index(drop=True)
    write_raw_csv(tmp_path / "ID901.csv", s, pad=PadRecording(pad.time[keep], pad.frames[keep]))
    assert io.load_pad(tmp_path / "ID901.csv", layout).n_missing == 3


def test_pad_with_too_few_columns_is_explained(tmp_path):
    pad, layout = make_pad(10)
    write_raw_csv(tmp_path / "ID901.csv", make_samples([(0, 100)] * 10), pad=pad)
    bigger = type(layout)(rows=10, cols=10, pitch_mm=10, x0=0, z0=0)
    with pytest.raises(DataError, match="does not have 100 pad columns"):
        io.load_pad(tmp_path / "ID901.csv", bigger)


def test_geometry_file_overrides_the_built_in_one(tmp_path):
    write_raw_csv(tmp_path / "ID901.csv", make_samples([(0, 100)] * 10))
    geometry = {"breasts": {"posZ": {"centre_x": 0, "centre_z": 90, "radius": 60}},
                "lumps": [{"lump_id": 1, "breast": "posZ", "x": 10, "z": 100, "diameter_mm": 15}]}
    (tmp_path / "geometry.json").write_text(json.dumps(geometry))
    data = io.load_dataset(tmp_path)
    assert list(data.geometry.breasts) == ["posZ"] and len(data.geometry.lumps) == 1


def test_notes_round_trip(tmp_path):
    io.save_notes(tmp_path, {"ID901": "press deeper"})
    assert io.load_notes(tmp_path) == {"ID901": "press deeper"}
    assert io.load_notes(tmp_path / "missing") == {}


@needs_real
def test_real_raw_data_loads():
    raw = io.load_dataset(REAL, "raw")
    assert len(raw.exams) == 14 and not raw.problems and raw.surface is not None
    assert sum(e.pad_path is not None for e in raw.exams) == 5
    pad = io.load_pad(raw.exam("ID014").pad_path, raw.geometry.pad)
    assert pad.frames.shape[1:] == (44, 52) and pad.frames.max() < 0.01


@pytest.mark.skipif(set(io.available_versions(REAL)) != set(config.VERSIONS),
                    reason="the filtered versions are not in data/real on this computer")
def test_real_filtered_versions_load():
    maf = io.load_dataset(REAL, "maf")
    assert len(maf.exams) == 14 and all(e.pad_path is not None for e in maf.exams)
    hff = io.load_dataset(REAL, "hff")
    assert [e.exam_id for e in hff.exams] == ["ID013", "ID014", "ID015", "ID016", "ID018", "ID019"]
    assert len(hff.problems) == 10                           # 9 low-precision copies and test10.csv
