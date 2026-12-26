"""The Task Pane add-in (addin/VulcanGearAddin.cs): switched on and off for this Windows account.

SOLIDWORKS looks for add-ins under HKEY_LOCAL_MACHINE, which only an administrator may write; the installer
does that when it installs for all users. Without those rights the app loads the add-in itself, whenever it
talks to SOLIDWORKS (`attach`).
"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from . import __version__, paths

log = logging.getLogger(__name__)

GUID = "{7C1B5B0E-3B7C-4B52-9C40-5A2E6C1D8F63}"  # also in addin/VulcanGearAddin.cs and installer.iss
PROGID = "VulcanGear.Addin"
DLL = (paths.BUNDLE / "addin" if paths.FROZEN else paths.ROOT / "addin" / "bin") / "VulcanGearAddin.dll"
CLASSES = rf"Software\Classes\CLSID\{GUID}"
STARTUP = rf"Software\SolidWorks\AddInsStartup\{GUID}"  # 0 = this account does not want it
OWN = r"Software\Vulcan Augmetics\Vulcan Gear"  # what the add-in starts, and in which language it talks


def command() -> str:
    """How the add-in starts this program."""
    if paths.FROZEN:
        return subprocess.list2cmdline([str(paths.ROOT / "VulcanGear.exe")])
    return subprocess.list2cmdline([str(Path(sys.executable).with_name("pythonw.exe")), "-m", "vulcan_gear", "desktop"])


def _values() -> list[tuple[str, str, str]]:
    """Key, name, value: what `regasm /codebase` would write, for this account only."""
    server = CLASSES + r"\InprocServer32"
    return [
        (CLASSES, "", PROGID),
        (CLASSES + r"\ProgId", "", PROGID),
        (server, "", "mscoree.dll"),
        (server, "ThreadingModel", "Both"),
        (server, "Class", PROGID),
        (server, "Assembly", "VulcanGearAddin, Version=1.0.0.0, Culture=neutral, PublicKeyToken=null"),
        (server, "RuntimeVersion", "v4.0.30319"),
        (server, "CodeBase", DLL.as_uri()),
        (rf"Software\Classes\{PROGID}", "", PROGID),
        (rf"Software\Classes\{PROGID}\CLSID", "", GUID),
    ]


def _delete(key: str) -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_ALL_ACCESS) as k:
            while winreg.QueryInfoKey(k)[0]:
                _delete(rf"{key}\{winreg.EnumKey(k, 0)}")
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
    except FileNotFoundError:
        pass


def available() -> bool:
    return sys.platform == "win32" and DLL.is_file()


def _registered(root: Any) -> bool:
    """With the file of this copy of the program."""
    import winreg

    try:
        with winreg.OpenKey(root, CLASSES + r"\InprocServer32") as k:
            return unquote(str(winreg.QueryValueEx(k, "CodeBase")[0])).lower() == unquote(DLL.as_uri()).lower()
    except OSError:
        return False


def _for_everyone() -> bool:
    """The installer has registered it for all users: here it can only be left out at the start."""
    import winreg

    return _registered(winreg.HKEY_LOCAL_MACHINE)


def installed() -> bool:
    """Switched on for this account."""
    if sys.platform != "win32":
        return False
    import winreg

    if not _for_everyone():
        return _registered(winreg.HKEY_CURRENT_USER)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP) as k:
            return bool(winreg.QueryValueEx(k, "")[0])
    except OSError:
        return True


def tell(lang: str) -> None:
    """For the add-in: the program to start and the language of its window."""
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, OWN) as k:
        for name, value in (("Command", command()), ("Language", lang), ("Version", __version__)):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def switch(on: bool, lang: str = "en") -> None:
    import winreg

    if _for_everyone():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, STARTUP) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_DWORD, int(on))
        if on:
            tell(lang)
        return
    if not on:
        _delete(CLASSES)
        _delete(rf"Software\Classes\{PROGID}")
        return
    if not available():
        raise FileNotFoundError(DLL)
    for key, name, value in _values():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
    tell(lang)


def attach(app: Any) -> bool:
    """Loads the add-in into this SOLIDWORKS if it is switched on and not there yet. Never disturbs the caller."""
    try:
        if not installed() or not available():
            return False
        if app.GetAddInObject(PROGID) is not None:
            return True
        return int(app.LoadAddIn(str(DLL))) in (0, 2)  # done, was there already
    except Exception:  # noqa: BLE001 - the panel is only a convenience
        log.warning("The Task Pane add-in was not loaded", exc_info=True)
        return False


def detach(app: Any) -> None:
    try:
        app.UnloadAddIn(str(DLL))
    except Exception:  # noqa: BLE001
        log.warning("The Task Pane add-in was not unloaded", exc_info=True)


__all__ = ["DLL", "GUID", "PROGID", "attach", "available", "command", "detach", "installed", "switch", "tell"]
