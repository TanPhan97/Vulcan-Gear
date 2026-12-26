"""Autosave and backup: version history, retention, folder setting, crash recovery (tmp folders)."""

import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta

import pytest

from vulcan_gear import backup as bk

DEAD = "1-1"  # session of a process that cannot be running: pid 1 with that start time


@pytest.fixture
def b(tmp_path):
    return bk.Backup("Vulcan Test", tmp_path / "local")


def _save(path, text, when=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if when is not None:
        os.utime(path, (when.timestamp(), when.timestamp()))
    return path


def _texts(b, path, **kw):
    return [v.path.read_text(encoding="utf-8") for v in b.versions(path, **kw)]


# --- settings -----------------------------------------------------------------------------------


def test_settings_survive_restart_and_reject_bad_values(b, tmp_path):
    b.update(minutes=10, keep=5, autosave=False)
    again = bk.Backup("Vulcan Test", tmp_path / "local").settings
    assert (again.minutes, again.keep, again.autosave, again.versions) == (10, 5, False, True)
    assert b.update(minutes=0, keep=10**9).minutes == bk.MINUTES_RANGE[0]
    assert b.settings.keep == bk.KEEP_RANGE[1]
    assert bk.Settings.from_dict({"minutes": "x", "keep": True, "folder": 3}) == bk.Settings()


def test_damaged_settings_file_gives_defaults(tmp_path):
    _save(tmp_path / "local" / "backup.json", "{ not json")
    assert bk.Backup("Vulcan Test", tmp_path / "local").settings == bk.Settings()


def test_settings_changed_by_another_window_apply_here_too(b, tmp_path):
    assert b.settings.keep == 20
    bk.Backup("Vulcan Test", tmp_path / "local").update(keep=7, folder=str(tmp_path / "x"))
    assert b.settings.keep == 7 and b.root() == tmp_path / "x" / "Vulcan Test"
    (tmp_path / "local" / "backup.json").write_text("", encoding="utf-8")  # being written
    assert b.settings.keep == 7


def test_backup_folder_is_a_setting(b, tmp_path):
    src = _save(tmp_path / "work" / "arm.vfea", "one")
    b.update(folder=str(tmp_path / "other drive" / "backups"))
    assert b.version(src) and b.flush()
    root = tmp_path / "other drive" / "backups" / "Vulcan Test"
    assert b.root() == root and [v.path.parent.parent for v in b.versions(src)] == [root]
    assert not b.default_root.exists()
    assert b.update(folder="").folder == "" and b.root() == b.default_root


def test_old_and_new_backup_folder_are_listed_together(b, tmp_path):
    """The folder is changed between two saves within one second: same file name in both folders."""
    src, when = tmp_path / "arm.vfea", datetime(2026, 5, 4, 10, 0, 0)
    b.version(_save(src, "before", when))
    assert b.flush()
    b.update(folder=str(tmp_path / "chosen"))
    b.version(src)  # opened again: the same content goes to the new folder too
    assert b.flush() and _texts(b, src) == ["before"]
    b.update(folder=str(tmp_path / "other"))
    b.version(_save(src, "after!", when))
    assert b.flush() and _texts(b, src) == ["after!", "before"]  # equal size, other content
    assert b.projects()[0]["count"] == 2


@pytest.mark.parametrize("folder", ["relative/path", "x"])
def test_relative_backup_folder_is_refused(b, folder):
    with pytest.raises(bk.FolderError) as e:
        b.update(folder=folder)
    assert e.value.code == "absolute" and b.settings.folder == ""


def test_unwritable_backup_folder_is_refused(b, tmp_path):
    blocker = _save(tmp_path / "file.txt", "a file, not a folder")
    with pytest.raises(bk.FolderError) as e:
        b.update(folder=str(blocker / "sub"))
    assert e.value.code == "write" and b.settings.folder == ""


# --- version history ----------------------------------------------------------------------------


def test_every_save_adds_a_version_and_equal_content_does_not(b, tmp_path):
    src = tmp_path / "work" / "arm.vfea"
    t0 = datetime(2026, 12, 24, 9, 0, 0)
    for i, text in enumerate(["one", "two", "two", "three"]):
        _save(src, text, t0 + timedelta(minutes=i))
        assert b.version(src) and b.flush()
    assert _texts(b, src) == ["three", "two", "one"]
    newest = b.versions(src)[0]
    assert newest.path.name == "arm 2026-12-24 09-03-00.vfea" and newest.size == 5
    assert newest.to_dict()["time"] == "2026-12-24T09:03:00"
    assert src.read_text(encoding="utf-8") == "three"


def test_two_saves_within_a_second_are_two_versions(b, tmp_path):
    src, when = tmp_path / "arm.vfea", datetime(2026, 12, 24, 10, 0, 0)
    for text in ("one", "two", "three"):
        assert b.version(_save(src, text, when)) and b.flush()
    assert _texts(b, src) == ["three", "two", "one"]
    assert b.version(_save(src, "one", when)) and b.flush()  # an old file was put back
    assert _texts(b, src) == ["three", "two", "one"]


def test_same_name_in_two_folders_has_two_histories(b, tmp_path):
    a, c = _save(tmp_path / "a" / "x.vp", "a"), _save(tmp_path / "c" / "x.vp", "c")
    assert b.version(a) and b.version(c) and b.flush()
    assert _texts(b, a) == ["a"] and _texts(b, c) == ["c"]
    assert {p["source"] for p in b.projects()} == {str(a), str(c)}
    assert {p["name"] for p in b.projects()} == {"x"}


def test_name_replaces_the_file_stem(b, tmp_path):
    src = _save(tmp_path / "E10-WI01-R00.vins" / "project.json", "{}")
    assert b.version(src, name="E10-WI01-R00") and b.flush()
    v = b.versions(src, name="E10-WI01-R00")[0]
    assert v.path.name.startswith("E10-WI01-R00 ") and v.path.suffix == ".json"


def test_old_versions_are_dropped_but_one_per_day_stays(b, tmp_path):
    b.update(keep=3)
    src = tmp_path / "arm.vfea"
    now = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
    times = [now - timedelta(days=d, minutes=m) for d in (45, 9, 2, 0) for m in (20, 10, 0)]
    for t in times:
        _save(src, t.isoformat(), t)
        assert b.version(src) and b.flush()
    kept = [v.time for v in b.versions(src)]
    today = [now, now - timedelta(minutes=10), now - timedelta(minutes=20)]
    assert kept == today + [now - timedelta(days=2), now - timedelta(days=9)]


def test_history_has_a_size_limit_but_keeps_two(b, tmp_path, monkeypatch):
    monkeypatch.setattr(bk, "MAX_BYTES", 250)
    src = tmp_path / "big.vfea"
    t0 = datetime.now().replace(microsecond=0) - timedelta(minutes=30)
    for i in range(5):
        _save(src, str(i) * 100, t0 + timedelta(minutes=i))
        assert b.version(src) and b.flush()
    assert [t[0] for t in _texts(b, src)] == ["4", "3"]


def test_files_of_the_user_in_the_backup_folder_are_left_alone(b, tmp_path):
    b.update(keep=1)
    src = tmp_path / "arm.vfea"
    old = datetime.now() - timedelta(days=60)
    _save(src, "one", old)
    assert b.version(src) and b.flush()
    mine = b.versions(src)[0].path.parent / "notes.txt"
    mine.write_text("keep me", encoding="utf-8")
    _save(src, "two")
    assert b.version(src) and b.flush()
    assert _texts(b, src) == ["two"] and mine.read_text(encoding="utf-8") == "keep me"


def test_frequent_autosaves_share_a_version_and_the_newest_state_is_kept(b, tmp_path):
    src = tmp_path / "wi.json"
    t0 = datetime.now().replace(microsecond=0) - timedelta(minutes=5)
    _save(src, "opened", t0)
    assert b.version(src, every=600) and b.flush()
    for i in range(1, 6):
        _save(src, f"autosave {i}", t0 + timedelta(seconds=2 * i))
        assert b.version(src, every=600)
    assert _texts(b, src) == ["opened"]  # still waiting for its turn
    assert b.flush()  # app closes
    assert _texts(b, src) == ["autosave 5", "opened"]


def test_unreachable_backup_folder_falls_back_and_reports(b, tmp_path):
    b.update(folder=str(tmp_path / "usb"))
    (tmp_path / "usb").rmdir()
    _save(tmp_path / "usb", "the drive is gone")
    src = _save(tmp_path / "arm.vfea", "one")
    assert b.version(src) and b.flush()
    assert _texts(b, src) == ["one"] and b.versions(src)[0].path.is_relative_to(b.default_root)
    assert "usb" in b.status()["last_error"]


def test_backups_off_or_missing_file_never_raise(b, tmp_path):
    assert b.version(tmp_path / "missing.vfea") is False
    b.update(versions=False)
    assert b.version(_save(tmp_path / "arm.vfea", "one")) is False
    assert b.projects() == []


def test_a_backup_file_has_no_history_of_its_own(b, tmp_path):
    src = _save(tmp_path / "arm.vfea", "one")
    assert b.version(src) and b.flush()
    copy = b.versions(src)[0].path
    assert b.owns(copy) and not b.owns(src) and b.version(copy) is False
    assert not b.owns(b.default_root / ".." / ".." / "arm.vfea")
    elsewhere = tmp_path / "mapped drive" / copy.parent.name  # the same folder by another path
    assert b.owns(elsewhere / copy.name) and not b.owns(elsewhere / "arm.vfea")
    rec = b.autosave("1", "arm", src, ".vfea", lambda p: p.write_text("x"))
    assert b.owns(rec) and b.owns(tmp_path / "mapped drive" / "autosave" / rec.name)
    assert b.versions_of("../" + copy.parent.name) == []


def test_saves_from_many_threads(b, tmp_path):
    files = [tmp_path / f"p{i}.vst" for i in range(6)]

    def work(p):
        for i in range(10):
            _save(p, f"{p.stem}-{i}")
            assert b.version(p)

    threads = [threading.Thread(target=work, args=(p,)) for p in files]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert b.flush()
    assert all(_texts(b, p)[0] == f"{p.stem}-9" for p in files)
    assert not any((b.local / "backup-staging").iterdir())


# --- crash recovery -----------------------------------------------------------------------------


def _crashed(b, doc="1", name="arm", source="D:/work/arm.vfea", text="unsaved", session=DEAD):
    """Recovery copy as left by another, ended process."""
    other = bk.Backup(b.app_name, b.local)
    other.session = session
    assert other.autosave(doc, name, source, ".vfea", lambda p: _save(p, text)) is not None


def test_recovery_copy_of_a_crashed_session_is_offered(b):
    _crashed(b)
    (r,) = b.recoverable()
    assert (r["name"], r["source"]) == ("arm", "D:/work/arm.vfea")
    with open(r["path"], encoding="utf-8") as f:
        assert f.read() == "unsaved"
    b.discard(r["id"])
    assert b.recoverable() == [] and list(b.autosave_dir.iterdir()) == []


def test_running_app_is_not_offered_and_clean_exit_leaves_nothing(b):
    out = b.autosave("1", "arm", None, ".vfea", lambda p: _save(p, "x"))
    assert out is not None and out.read_text(encoding="utf-8") == "x"
    _crashed(b, session=b.session)  # a second window of the running app
    assert b.recoverable() == []
    b.drop("1")
    b.autosave("2", "leg", None, ".vfea", lambda p: _save(p, "y"))
    b.drop_all()
    assert list(b.autosave_dir.iterdir()) == []


def test_copies_of_a_crashed_page_are_offered_in_the_same_session(b):
    b.autosave("1", "arm", "D:/work/arm.vst", ".vst", lambda p: _save(p, "before the crash"))
    b.abandon()  # the page was loaded again
    (r,) = b.recoverable()
    assert (r["name"], r["source"]) == ("arm", "D:/work/arm.vst")
    b.autosave("1", "arm", None, ".vst", lambda p: _save(p, "new work"))
    b.drop("1")
    b.drop_all()  # normal end without an answer: offered at the next start
    assert b.recoverable() == [r]
    with open(r["path"], encoding="utf-8") as f:
        assert f.read() == "before the crash"
    b.discard(r["id"])
    assert list(b.autosave_dir.iterdir()) == []


def test_session_of_an_ended_process_is_dead(b):
    code = "import os, sys; print(os.getpid(), flush=True); sys.stdin.read()"
    p = subprocess.Popen(
        [sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    pid = int(p.stdout.readline())
    start = bk._process_start(pid)
    assert start is not None and bk._session_alive(f"{pid}-{start}")
    p.communicate("")
    assert not bk._session_alive(f"{pid}-{start}")


def test_failed_autosave_keeps_the_previous_copy(b):
    b.autosave("1", "arm", None, ".vfea", lambda p: _save(p, "good"))

    def broken(p):
        _save(p, "half")
        raise RuntimeError("disk full")

    assert b.autosave("1", "arm", None, ".vfea", broken) is None
    files = {f.name.split(".", 1)[1]: f for f in b.autosave_dir.iterdir()}
    assert set(files) == {"vfea", "recovery.json"}
    assert files["vfea"].read_text(encoding="utf-8") == "good" and "disk full" in b.last_error


def test_recovery_entry_cannot_point_outside_the_folder(b, tmp_path):
    secret = _save(tmp_path / "local" / "secret.vfea", "secret")
    meta = {"name": "x", "file": "../secret.vfea"}
    _save(b.autosave_dir / f"{DEAD}__1.recovery.json", json.dumps(meta))
    assert b.recoverable() == []
    b.discard("../secret")
    assert secret.is_file()


def test_saving_or_closing_wins_over_a_copy_being_written(b):
    b.autosave("1", "arm", None, ".vfea", lambda p: _save(p, "older"))

    def closed_meanwhile(p):
        with p.open("w", encoding="utf-8") as f:  # Windows cannot delete this file right now
            f.write("newer")
            b.drop("1")

    assert b.autosave("1", "arm", None, ".vfea", closed_meanwhile) is None
    turn = b.turn("2")  # content collected, then the app closes before the worker thread starts
    b.drop_all()
    assert b.autosave("2", "leg", None, ".vfea", lambda p: _save(p, "late"), turn) is None
    assert list(b.autosave_dir.iterdir()) == [] and b.last_error == ""
