"""Connection to SOLIDWORKS 2026 or later through COM (pywin32, late bound).

A running SOLIDWORKS is used as it is; otherwise the newest installed version is started. The user's
documents are never touched: the builder only makes new ones.
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
import threading
import time
import types
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

PROGID = "SldWorks.Application"
MIN_VERSION = 34  # SOLIDWORKS 2026; the year is version + 1992
START_SECONDS = 180
BUSY = {-2147418111, -2147417846}  # RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER
# RPC_E_DISCONNECTED, RPC_S_SERVER_UNAVAILABLE, RPC_S_CALL_FAILED
GONE = {-2147417848, -2147023174, -2147023170}
IS_BUSY = "SOLIDWORKS is busy. Finish the command or close the dialog that is open there, then try again"
LOCK = threading.Lock()  # one COM conversation at a time


class SolidWorksError(RuntimeError):
    """`text` is a template for the UI's translation, `vars` fills it."""

    def __init__(self, text: str, **values: Any) -> None:
        super().__init__(text.format(**values))
        self.text = text
        self.vars = values


def val(obj: Any, name: str, *args: Any) -> Any:
    """Property value or method result: late-bound COM exposes either."""
    a = getattr(obj, name)
    return a(*args) if args or isinstance(a, types.MethodType | types.FunctionType) else a


def nothing() -> Any:
    """A null object argument."""
    import pythoncom
    from win32com.client import VARIANT

    return VARIANT(pythoncom.VT_DISPATCH, None)


def doubles(values: list[float]) -> Any:
    import pythoncom
    from win32com.client import VARIANT

    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, values)


def out_long() -> Any:
    import pythoncom
    from win32com.client import VARIANT

    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)


def year(major: int) -> int:
    return major + 1992


def installed() -> list[int]:
    """Major versions registered on this computer, oldest first."""
    if sys.platform != "win32":
        return []
    import winreg

    found = []
    with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\SolidWorks") as root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            m = re.fullmatch(r"SOLIDWORKS (\d{4})", winreg.EnumKey(root, i), re.IGNORECASE)
            if not m:
                continue
            major = int(m[1]) - 1992
            with contextlib.suppress(OSError):
                winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, f"{PROGID}.{major}"))
                found.append(major)
    return sorted(found)


def _major(app: Any) -> int:
    return int(str(val(app, "RevisionNumber")).split(".")[0])


def _silent(app: Any) -> str:
    """Why SOLIDWORKS does not answer: "busy" (it refuses calls during a command) or "gone"; "" if it answers."""
    import pythoncom

    try:
        app._oleobj_.GetIDsOfNames(0, "RevisionNumber")
    except pythoncom.com_error as e:
        return "busy" if e.hresult in BUSY else "gone"
    return ""


def _active() -> Any:
    """The running SOLIDWORKS, or None. VGEAR_SW_PID names one of several (the live tests start their own)."""
    import win32com.client as wc

    if pid := os.environ.get("VGEAR_SW_PID"):
        return _by_process(int(pid))
    try:
        return wc.GetActiveObject(PROGID)
    except Exception:  # noqa: BLE001 - not running
        return None


def _by_process(pid: int) -> Any:
    import pythoncom
    import win32com.client as wc

    table, context = pythoncom.GetRunningObjectTable(), pythoncom.CreateBindCtx(0)
    for moniker in table.EnumRunning():
        with contextlib.suppress(pythoncom.com_error):
            if moniker.GetDisplayName(context, None) == f"SolidWorks_PID_{pid}":
                return wc.Dispatch(table.GetObject(moniker).QueryInterface(pythoncom.IID_IDispatch))
    return None


def status() -> dict[str, Any]:
    """What the status bar shows. Starts nothing."""
    versions = installed()
    out: dict[str, Any] = {
        "installed": [year(v) for v in versions],
        "supported": any(v >= MIN_VERSION for v in versions),
        "running": False, "version": "", "busy": LOCK.locked(),
    }  # fmt: skip
    if sys.platform != "win32" or not versions or out["busy"]:
        return out
    import pythoncom

    if not LOCK.acquire(blocking=False):
        return {**out, "busy": True}
    try:
        pythoncom.CoInitialize()
        try:
            app = _active()
            if app is not None:
                rev = str(val(app, "RevisionNumber"))
                major = int(rev.split(".")[0])
                out |= {"running": True, "version": f"{year(major)} ({rev})", "supported": major >= MIN_VERSION}
            del app
        except Exception:  # noqa: BLE001 - starting up or a dialog is open: running, but no answer
            out["running"] = True
        finally:
            pythoncom.CoUninitialize()
    finally:
        LOCK.release()
    return out


def _start(report: Callable[[], None]) -> Any:
    import pythoncom
    import win32com.client as wc

    versions = installed()
    if not versions:
        raise SolidWorksError("SOLIDWORKS is not installed on this computer")
    if versions[-1] < MIN_VERSION:
        raise SolidWorksError("SOLIDWORKS {year} is too old: Vulcan Gear needs 2026 or later", year=year(versions[-1]))
    app = wc.Dispatch(f"{PROGID}.{versions[-1]}")
    end = time.monotonic() + START_SECONDS
    while True:
        report()
        with contextlib.suppress(pythoncom.com_error, AttributeError):
            if val(app, "StartupProcessCompleted"):
                break
        if time.monotonic() > end:
            raise SolidWorksError("SOLIDWORKS did not start in time. Start it yourself, then try again")
        time.sleep(0.5)
    app.UserControl = True  # stays open when this app lets go of it
    app.Visible = True
    return app


@contextmanager
def session(start: bool = True, report: Callable[[], None] = lambda: None) -> Iterator[Any]:
    """The SOLIDWORKS application object, for this thread."""
    if sys.platform != "win32":
        raise SolidWorksError("SOLIDWORKS needs Windows")
    import pythoncom

    if not LOCK.acquire(timeout=5):
        raise SolidWorksError("SOLIDWORKS is still working on the last request")
    try:
        pythoncom.CoInitialize()
        app = None
        try:
            app = _active()
            if app is None:
                if not start:
                    raise SolidWorksError("SOLIDWORKS is not running")
                app = _start(report)
            major = _major(app)
            if major < MIN_VERSION:
                raise SolidWorksError(
                    "SOLIDWORKS {year} is running: Vulcan Gear needs 2026 or later", year=year(major))
            yield app
        except pythoncom.com_error as e:
            if e.hresult in BUSY:
                raise SolidWorksError(IS_BUSY) from e
            if e.hresult in GONE:
                raise SolidWorksError("SOLIDWORKS was closed or crashed while it was working") from e
            raise SolidWorksError("SOLIDWORKS reported an error: {error}", error=str(e.strerror or e)) from e
        except AttributeError as e:  # late binding hides the COM error of a server that is dead or refuses the call
            why = _silent(app) if app is not None else ""
            if why == "busy":
                raise SolidWorksError(IS_BUSY) from e
            if why:
                raise SolidWorksError("SOLIDWORKS was closed or crashed while it was working") from e
            raise
        finally:
            del app
            pythoncom.CoUninitialize()
    finally:
        LOCK.release()
