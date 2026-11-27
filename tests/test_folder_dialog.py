"""The "Browse…" folder window: the chosen path comes back, and cancelling gives None."""

import subprocess

from api import folder_dialog


def _fake_run(stdout, returncode=0, stderr=""):
    def run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)
    return run


def test_returns_the_chosen_folder(monkeypatch):
    monkeypatch.setattr(folder_dialog.subprocess, "run", _fake_run("/Users/me/data/\n"))
    assert folder_dialog.choose_folder("/Users/me") == "/Users/me/data"


def test_cancelling_gives_none(monkeypatch):
    monkeypatch.setattr(folder_dialog.subprocess, "run",
                        _fake_run("", returncode=1, stderr="execution error: User canceled. (-128)"))
    assert folder_dialog.choose_folder("/Users/me") is None
