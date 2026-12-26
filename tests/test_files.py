import pytest

from companion import files
from companion.brain import split_mood


def test_stays_in_allowed_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "roots", lambda: [(tmp_path / "Desktop").resolve()])
    files.save_file("Desktop/a.txt", "hi")
    assert files.read_file("Desktop/a.txt") == "hi"
    for bad in ("Desktop/../x.txt", "Desktop/run.bat"):
        with pytest.raises(ValueError):
            files.save_file(bad, "")
    with pytest.raises(ValueError):
        files.delete_path("Desktop")


def test_split_mood():
    assert split_mood("[Happy] Yay!") == ("happy", "Yay!")
    assert split_mood("plain") == ("neutral", "plain")
