"""Synthetic media only. Exercise the same folder picker and playback API as the desktop app."""

import json
import shutil
import urllib.error
from zipfile import ZipFile

import numpy as np
import pytest

from api import config
from api.store import Store
from desktop.launcher import follow_open_folder, last_folder
from scripts.package_data import package_data
from tests.test_api import get, post


def test_portable_zip_and_playback(api_url, data_folder, tmp_path):
    clips = data_folder / "videos"
    clips.mkdir()
    (clips / "camera.MOV").write_bytes(b"test video bytes")
    (clips / "unmatched.mp4").write_bytes(b"unrelated")
    (data_folder / "users.json").write_text("{}")
    (data_folder / "trainer_notes.json").write_text("{}")
    (data_folder / "model").mkdir()
    np.savez(data_folder / "model/surface_heightmap.npz", x=[0, 1], z=[0, 1], height=np.ones((2, 2)))
    (data_folder / "videos.csv").write_text(
        "subject,video_file,video_offset_s,source_files\nID101,camera.MOV,-3.5,private\n")
    output = tmp_path / "review.zip"
    assert package_data(data_folder, output) == (1, 2)
    extracted = tmp_path / "Another computer"
    with ZipFile(output) as archive:
        assert set(archive.namelist()) == {
            "raw data/ID101.csv", "raw data/ID102 09-09-2021 12-36.csv",
            "high force filtered/ID101_filtered.csv", "videos/ID101.mov", "videos.csv",
            "model/surface_heightmap.npz"}
        assert b"private" not in archive.read("videos.csv")
        archive.extractall(extracted)

    post(f"{api_url}/dataset/open", {"path": str(extracted / "raw data")})
    assert json.loads(get(f"{api_url}/surface")[2])["nx"] == 2
    assert post(f"{api_url}/dataset/version?version=hff", {})["version"] == "hff"
    url = f"{api_url}/exams/ID101/video"
    assert json.loads(get(url + "/info")[2]) == {"file": "ID101.mov", "offset": -3.5, "available": True}
    status, headers, body = get(url, {"Range": "bytes=5-9"})
    assert status == 206 and body == b"video" and headers["Cache-Control"] == "private, no-store"
    assert json.loads(get(f"{api_url}/videos")[2])["folder"] == str(extracted / "videos")
    post(url, {"offset": 1.25}, "PUT")
    assert "1.25" in (extracted / "videos.csv").read_text()
    assert "1.25" not in (data_folder / "videos.csv").read_text()


@pytest.mark.parametrize("file,offset", [("missing.mp4", "0"), ("../outside.mp4", "1"),
                                         ("empty.mov", "0"), ("clip.mp4", "inf"), ("clip.mp4", "")])
def test_broken_mapping_stops_export(data_folder, tmp_path, file, offset):
    (data_folder / "videos").mkdir()
    (data_folder / "outside.mp4").write_bytes(b"outside")
    (data_folder / "videos/empty.mov").touch()
    (data_folder / "videos/clip.mp4").write_bytes(b"clip")
    (data_folder / "videos.csv").write_text(f"subject,video_file,video_offset_s\nID101,{file},{offset}\n")
    output = tmp_path / "review.zip"
    with pytest.raises(ValueError, match="ID101"):
        package_data(data_folder, output)
    assert not output.exists()


def test_switching_folders_keeps_video_matches_separate(api_url, data_folder):
    # Reuse the default fixture's ID and filename in a different study, with no manifest.
    (data_folder / "raw data/ID101.csv").rename(data_folder / "raw data/ID201.csv")
    (data_folder / "videos").mkdir()
    (data_folder / "videos/ID201.mp4").write_bytes(b"another video")
    url = f"{api_url}/exams/ID201/video"
    post(f"{api_url}/dataset/open", {"path": str(data_folder)})
    assert json.loads(get(url + "/info")[2])["file"] is None
    post(url, {"file": "ID201.mp4", "offset": 2}, "PUT")
    assert get(url)[2] == b"another video"
    assert (data_folder / "videos.csv").is_file()
    (data_folder / "outside.mp4").write_bytes(b"outside")
    (data_folder / "videos.csv").write_text("subject,video_file\nID201,../outside.mp4\n")
    post(f"{api_url}/dataset/open", {"path": str(data_folder)})
    assert not json.loads(get(url + "/info")[2])["available"]
    with pytest.raises(urllib.error.HTTPError) as error:
        get(url)
    assert error.value.code == 400


def test_desktop_remembers_root_above_backup_and_respects_override(data_folder, tmp_path, monkeypatch):
    for name in ("DATA_DIR", "MODEL_DIR", "VIDEOS_DIR"):
        monkeypatch.setattr(config, name, getattr(config, name))
    monkeypatch.setenv("PALPATION_VIDEOS_DIR", str(tmp_path / "separate clips"))
    picked = data_folder / "Backup" / "raw data"
    shutil.copytree(data_folder / "raw data", picked)
    settings = tmp_path / "settings.json"
    store = Store()
    follow_open_folder(store, settings)
    store.open(picked)
    assert last_folder(settings) == data_folder
    assert store.videos_dir == tmp_path / "separate clips"
