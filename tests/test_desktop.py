"""What the desktop app relies on in the backend: switching the data folder and hearing about each open."""

from api import config
from api.store import Store


def test_use_data_dir_moves_model_and_videos_but_not_the_login_file(monkeypatch, tmp_path):
    for name in ("DATA_DIR", "MODEL_DIR", "VIDEOS_DIR", "USERS_FILE"):
        monkeypatch.setattr(config, name, getattr(config, name))     # put back after the test
    monkeypatch.delenv("PALPATION_VIDEOS_DIR", raising=False)
    users = config.USERS_FILE
    config.use_data_dir(tmp_path)
    assert config.DATA_DIR == tmp_path
    assert config.MODEL_DIR == tmp_path / "model"
    assert config.VIDEOS_DIR == tmp_path / "videos"
    assert config.USERS_FILE == users


def test_store_calls_on_open_after_each_open(data_folder):
    opened = []
    store = Store()
    store.on_open = opened.append
    store.open(data_folder, "raw")
    store.open(data_folder, "hff")
    assert opened == [data_folder, data_folder]
