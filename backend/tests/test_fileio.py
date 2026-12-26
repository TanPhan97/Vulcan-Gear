"""Files are replaced completely or not at all (fileio.py)."""

import os

import pytest

from vulcan_gear import fileio


def test_writes_text_and_bytes_and_creates_the_folder(tmp_path):
    f = tmp_path / "new" / "a.txt"
    fileio.write_atomic(f, "tiếng Việt\n")
    assert f.read_bytes() == "tiếng Việt\n".encode()
    fileio.write_atomic(f, b"\x00\xff")
    assert f.read_bytes() == b"\x00\xff"
    assert os.listdir(f.parent) == ["a.txt"]


def test_a_failed_write_keeps_the_old_file(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_text("old", encoding="utf-8")

    def full(_fd):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(fileio.os, "fsync", full)
    with pytest.raises(OSError, match="No space"):
        fileio.write_atomic(f, "new")
    assert f.read_text(encoding="utf-8") == "old"
    assert os.listdir(tmp_path) == ["a.txt"]


def test_a_file_in_use_is_waited_for(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_text("old", encoding="utf-8")
    real, tries = os.replace, []

    def busy_twice(a, b):
        tries.append(a)
        if len(tries) < 3:
            raise PermissionError(13, "in use")
        real(a, b)

    monkeypatch.setattr(fileio.os, "replace", busy_twice)
    monkeypatch.setattr(fileio.time, "sleep", lambda _s: None)
    fileio.write_atomic(f, "new")
    assert f.read_text(encoding="utf-8") == "new" and len(tries) == 3

    monkeypatch.setattr(fileio.os, "replace", lambda *_: (_ for _ in ()).throw(PermissionError()))
    with pytest.raises(PermissionError):
        fileio.write_atomic(f, "newer")
    assert f.read_text(encoding="utf-8") == "new" and os.listdir(tmp_path) == ["a.txt"]
