"""Registration of the Task Pane add-in, in a registry that only exists here."""

import contextlib
import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vulcan_gear import addin, app, sw_build, sw_link
from vulcan_gear.loops import ASIDE
from vulcan_gear.model import Project


class FakeRegistry(types.ModuleType):
    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, REG_SZ, REG_DWORD, KEY_ALL_ACCESS = "", "HKLM/", 1, 4, 0

    def __init__(self) -> None:
        super().__init__("winreg")
        self.keys: dict[str, dict[str, str]] = {}

    @contextlib.contextmanager
    def CreateKey(self, root, key):
        assert not root  # nothing here may ask for administrator rights
        self.keys.setdefault(key, {})
        yield key

    @contextlib.contextmanager
    def OpenKey(self, root, key, *_):
        key = root + key
        if not any(k == key or k.startswith(key + "\\") for k in self.keys):
            raise FileNotFoundError(key)
        yield key

    def SetValueEx(self, key, name, _zero, _kind, value):
        self.keys[key][name] = value

    def QueryValueEx(self, key, name):
        if name not in self.keys.get(key, {}):
            raise FileNotFoundError(name)
        return self.keys[key][name], 1

    def _below(self, key):
        return sorted({k[len(key) + 1:].split("\\")[0] for k in self.keys if k.startswith(key + "\\")})

    def QueryInfoKey(self, key):
        return len(self._below(key)), len(self.keys.get(key, {})), 0

    def EnumKey(self, key, n):
        return self._below(key)[n]

    def DeleteKey(self, _root, key):
        assert not self._below(key)
        self.keys.pop(key, None)


@pytest.fixture
def registry(monkeypatch, tmp_path):
    fake = FakeRegistry()
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(sys, "platform", "win32")
    dll = tmp_path / "VulcanGearAddin.dll"
    dll.write_bytes(b"MZ")
    monkeypatch.setattr(addin, "DLL", dll)
    return fake


def test_switch_on_and_off(registry):
    assert addin.available() and not addin.installed()
    addin.switch(True, "vi")
    assert addin.installed()
    server = registry.keys[addin.CLASSES + r"\InprocServer32"]
    assert server["CodeBase"].startswith("file:///") and server["Class"] == addin.PROGID
    assert registry.keys[addin.OWN]["Language"] == "vi" and "vulcan" in registry.keys[addin.OWN]["Command"].lower()
    addin.switch(False)
    assert not addin.installed() and not [k for k in registry.keys if "Classes" in k]
    addin.switch(False)  # twice does no harm


def test_registered_for_all_users(registry):
    """That is left alone; the account only says whether SOLIDWORKS loads it."""
    path = "file:///" + str(addin.DLL).replace("\\", "/")  # as the installer writes it
    registry.keys["HKLM/" + addin.CLASSES + r"\InprocServer32"] = {"CodeBase": path}
    assert addin.installed()
    addin.switch(False)
    assert not addin.installed()
    addin.switch(True)
    assert addin.installed() and registry.keys[addin.STARTUP] == {"": 1}
    assert not [k for k in registry.keys if k.startswith(r"Software\Classes")]


def test_without_the_dll(registry):
    addin.DLL.unlink()
    assert not addin.available()
    with pytest.raises(FileNotFoundError):
        addin.switch(True)


def test_the_same_guid_everywhere():
    root = addin.paths.ROOT
    for file in ("addin/VulcanGearAddin.cs", "packaging/installer.iss"):
        assert addin.GUID.strip("{}") in (root / file).read_text(encoding="utf-8-sig")


class Sw:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def GetAddInObject(self, _name):
        return None

    def LoadAddIn(self, _path):
        self.calls.append("load")
        return 0

    def UnloadAddIn(self, _path):
        self.calls.append("unload")
        return 0


def test_the_panel_comes_with_the_first_look_at_solidworks(registry, monkeypatch):
    sw, state = Sw(), {"running": True, "supported": True, "version": "2026", "busy": False}
    monkeypatch.setattr(sw_link, "status", lambda: dict(state))
    monkeypatch.setattr(sw_link, "session", lambda **_: contextlib.nullcontext(sw))
    monkeypatch.setitem(app._panel, "tried", False)
    c = TestClient(app.app)
    assert c.get("/api/sw/addin").json() == {"available": True, "on": False}
    assert c.post("/api/sw/addin", json={"on": True, "lang": "vi"}).json()["on"] is True
    c.get("/api/sw/status")
    c.get("/api/sw/status")
    assert sw.calls == ["load", "load"]  # when it was switched on, and once by the status
    state.update(running=False, version="")
    c.get("/api/sw/status")
    state.update(running=True, version="2026")
    c.get("/api/sw/status")  # started again
    assert sw.calls == ["load"] * 3
    assert c.post("/api/sw/addin", json={"on": False}).json()["on"] is False
    assert sw.calls[-1] == "unload"


def test_open_from_solidworks(monkeypatch):
    c = TestClient(app.app)
    monkeypatch.setattr(sw_link, "session", lambda **_: contextlib.nullcontext(None))
    monkeypatch.setattr(sw_build, "read_project", lambda _sw: Project(name="From there"))
    assert c.post("/api/sw/open", json={}).json()["project"]["name"] == "From there"

    def none(_sw):
        raise sw_link.SolidWorksError("No document is open in SOLIDWORKS")

    monkeypatch.setattr(sw_build, "read_project", none)
    r = c.post("/api/sw/open", json={}).json()
    assert r["project"] is None and r["error"]["text"] == "No document is open in SOLIDWORKS"


def test_the_add_in_steps_aside_like_the_program():
    """Follower.Lead and sw_build.move_loop have to try the same places."""
    source = (Path(__file__).parents[2] / "addin" / "VulcanGearAddin.cs").read_text(encoding="utf-8")
    assert f"new[] {{ {', '.join(str(v) for v in ASIDE)} }}" in source
