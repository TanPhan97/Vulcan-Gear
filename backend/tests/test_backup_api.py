"""HTTP API of the backup settings, version history and recovery copies (backup_api.py)."""

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vulcan_gear import backup as bk
from vulcan_gear import backup_api


@pytest.fixture
def b(tmp_path):
    return bk.Backup("Vulcan Test", tmp_path / "local")


@pytest.fixture
def client(b):
    app = FastAPI()
    app.include_router(backup_api.router(b, ".proj"))
    return TestClient(app)


def _version(b, tmp_path, text="one"):
    src = tmp_path / "work" / "arm.proj"
    src.parent.mkdir(exist_ok=True)
    src.write_text(text, encoding="utf-8")
    assert b.version(src) and b.flush()
    return src


def test_settings_and_backup_folder(client, b, tmp_path):
    s = client.get("/api/backup").json()
    assert (s["autosave"], s["minutes"], s["folder"]) == (True, 5, "")
    assert s["root"] == s["default_root"] == str(b.default_root)

    s = client.put("/api/backup", json={"minutes": 10, "folder": str(tmp_path / "mine")}).json()
    assert (s["minutes"], s["root"]) == (10, str(tmp_path / "mine" / "Vulcan Test"))
    assert b.settings.minutes == 10

    r = client.put("/api/backup", json={"folder": "not/absolute"})
    assert r.status_code == 400 and r.json()["detail"].startswith("folder-absolute: ")
    (tmp_path / "file").write_text("x", encoding="utf-8")
    r = client.put("/api/backup", json={"folder": str(tmp_path / "file" / "sub")})
    assert r.status_code == 400 and r.json()["detail"].startswith("folder-write: ")
    assert b.settings.folder == str(tmp_path / "mine")

    assert client.put("/api/backup", json={"folder": ""}).json()["root"] == s["default_root"]


def test_open_folder_creates_it_first(client, b, monkeypatch):
    opened = []
    monkeypatch.setattr(backup_api.os, "startfile", opened.append, raising=False)
    assert client.post("/api/backup/open-folder").json() == {"path": str(b.root())}
    assert opened == [b.root()] and b.root().is_dir()


def test_history(client, b, tmp_path):
    src = _version(b, tmp_path)
    (f,) = client.get("/api/backup/files").json()
    assert (f["name"], f["source"], f["count"]) == ("arm", str(src), 1)
    (v,) = client.get(f"/api/backup/files/{f['key']}").json()
    assert Path(v["path"]).read_text(encoding="utf-8") == "one"
    assert client.get("/api/backup/files/unknown~1").json() == []


def test_recovery_copy_lives_until_the_work_is_saved(client, b):
    doc = {"doc": "project", "name": "arm", "source": "D:/arm.proj", "content": {"é": 1}}
    assert client.post("/api/backup/autosave", json=doc).json() == {"saved": True}
    (copy,) = b.autosave_dir.glob("*.proj")
    assert json.loads(copy.read_text(encoding="utf-8")) == {"é": 1}
    client.post("/api/backup/autosave/drop", json={"doc": "project"})
    assert list(b.autosave_dir.iterdir()) == []


def test_a_page_loaded_again_is_offered_the_work_of_the_page_before(client):
    assert client.post("/api/backup/recovery").json() == []
    doc = {"doc": "project", "name": "arm", "content": {"a": 1}}
    client.post("/api/backup/autosave", json=doc)
    (r,) = client.post("/api/backup/recovery").json()
    assert (r["name"], r["source"]) == ("arm", "")
    assert json.loads(Path(r["path"]).read_text(encoding="utf-8")) == {"a": 1}
    client.post("/api/backup/recovery/discard", json={"id": r["id"]})
    assert client.post("/api/backup/recovery").json() == []


def test_a_copy_that_cannot_be_written_is_reported(client, b, monkeypatch):
    b.autosave_dir.parent.mkdir(parents=True, exist_ok=True)
    b.autosave_dir.write_text("a file is in the way", encoding="utf-8")
    doc = {"doc": "project", "name": "arm", "content": {}}
    assert client.post("/api/backup/autosave", json=doc).json() == {"saved": False}
    assert "autosave arm" in client.get("/api/backup").json()["last_error"]
