"""Desktop shell: FastAPI in a background thread + pywebview window with custom title bar."""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import __version__, dialogs, paths, webwindow
from .fileio import write_atomic

TITLE = "Vulcan Gear"
PORT = 47691  # fixed: the browser keeps the UI settings per address (webwindow.local_socket)
# frontend/src/backup/session.ts: save question, recovery copies
ASK_SAVE = "window.__vulcanClose ? window.__vulcanClose() : false"
AUTOSAVE = "window.__vulcanAutosave && window.__vulcanAutosave()"
WINDOW_TITLE = f"{TITLE} {__version__} - gears for SOLIDWORKS"
APP_ID = "VulcanAugmetics.VulcanGear"
log = logging.getLogger("vulcan_gear.desktop")


def _wait_ready(server: Any, thread: threading.Thread, timeout: float = 30.0) -> None:
    """Until the uvicorn `server` in `thread` accepts requests."""
    end = time.monotonic() + timeout
    while not server.started:
        if not thread.is_alive():  # import error...: fail now, not after 30 s
            raise RuntimeError("Local server stopped before it was ready (see log)")
        if time.monotonic() > end:
            raise RuntimeError(f"Local server did not start within {timeout:.0f} s")
        time.sleep(0.02)


def _install_crash_hooks(log_dir) -> None:
    """Leave a trace of every crash in the log folder.

    Native crashes (WebView2/pythonnet) are dumped by faulthandler into crash_native.log;
    uncaught Python exceptions (main or any thread) go to the log."""
    import faulthandler

    global _fault_fp
    try:
        _fault_fp = open(log_dir / "crash_native.log", "a", encoding="utf-8")  # noqa: SIM115
        faulthandler.enable(_fault_fp, all_threads=True)
    except OSError:
        pass

    def hook(et, ev, tb):
        if not issubclass(et, KeyboardInterrupt):
            log.critical("Uncaught exception", exc_info=(et, ev, tb))
        sys.__excepthook__(et, ev, tb)

    def thread_hook(args):
        if args.exc_type is not SystemExit:
            log.critical("Uncaught exception in thread %s", getattr(args.thread, "name", "?"),
                         exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = hook
    threading.excepthook = thread_hook


_fault_fp = None


def _error_box(msg: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, msg, TITLE, 0x10)
    else:
        print(msg, file=sys.stderr)


def _windows(title: str) -> list[int]:
    """HWNDs of this process's top-level windows titled `title`."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    pid = os.getpid()
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd: int, _: int) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        if owner.value == pid and buf.value == title:
            found.append(hwnd)
        return True

    user32.EnumWindows(each, 0)
    return found


def _set_window_icon(title: str) -> None:
    """Window icon (pywebview's WinForms form shows python.exe's icon when run from source)."""
    if sys.platform != "win32" or not paths.ICON.is_file():
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    load = user32.LoadImageW
    load.restype = wintypes.HANDLE
    for hwnd in _windows(title):
        for which, size in ((1, 32), (0, 16)):  # ICON_BIG, ICON_SMALL
            h = load(None, str(paths.ICON), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            if h:
                user32.SendMessageW(hwnd, 0x80, which, h)  # WM_SETICON


BORDER_COLORS = {"dark": 0x453C36, "light": 0xDAD4CF}  # COLORREF 0x00BBGGRR of the --border token
# window background at startup = `window` token of the saved theme (vulcan_ui_standard §3: no flash)
WINDOW_BACKGROUNDS = {"dark": "#1d2025", "light": "#eef0f3"}
UI_SETTINGS_FILE = "ui_settings.json"


def _settings_path(path: Path | None) -> Path:
    return path if path is not None else paths.data_dir() / UI_SETTINGS_FILE


def load_theme(path: Path | None = None) -> str:
    """Saved theme ("dark" | "light"); missing/broken file -> "dark" (theme.ts default)."""
    try:
        data = json.loads(_settings_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "dark"
    return "light" if isinstance(data, dict) and data.get("theme") == "light" else "dark"


def save_theme(name: str, path: Path | None = None) -> bool:
    """Store the theme (other keys kept, atomic write). Unknown name -> ignored, False."""
    if name not in WINDOW_BACKGROUNDS:
        return False
    file = _settings_path(path)
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    if data.get("theme") == name:
        return True
    data["theme"] = name
    write_atomic(file, json.dumps(data, indent=2))
    return True


def window_background(theme: str) -> str:
    return WINDOW_BACKGROUNDS.get(theme, WINDOW_BACKGROUNDS["dark"])


def _set_dark_frame(title: str, dark: bool, hwnds: list[int] | None = None) -> None:
    """DWM frame follows the UI theme: immersive dark mode (system menu) and the 1 px Windows 11
    border in the `border` token (not the system accent colour, usually blue)."""
    if sys.platform != "win32":
        return
    import ctypes

    value = ctypes.c_int(1 if dark else 0)
    border = ctypes.c_uint(BORDER_COLORS["dark" if dark else "light"])
    for hwnd in _windows(title) if hwnds is None else hwnds:
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20, DWMWA_BORDER_COLOR = 34 (Windows 11; ignored on 10)
        for attribute, v in ((20, value), (34, border)):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(v), ctypes.sizeof(v)
            )


class DesktopApi:
    """Exposed to JS as `window.pywebview.api.*` (keep helpers private with a `_` prefix)."""

    def __init__(self) -> None:
        self._titlebar: Any = None
        self._guard: webwindow.Guard | None = None
        self._spacemouse: Any = None

    def doc_state(self, dirty: bool, lang: str = "") -> None:
        if self._guard is not None:
            self._guard.report(dirty, lang)

    def copies_written(self) -> None:
        if self._guard is not None:
            self._guard.copied()

    def close_now(self) -> None:
        if self._guard is not None:
            self._guard.close()

    def win_state(self) -> dict[str, bool]:
        tb = self._titlebar
        return {"custom": bool(tb and tb.active), "maximized": bool(tb and tb.zoomed())}

    def win_minimize(self) -> None:
        if self._titlebar:
            self._titlebar.minimize()

    def win_toggle_maximize(self) -> None:
        if self._titlebar:
            self._titlebar.toggle_maximize()

    def win_close(self) -> None:
        # Delay: closing synchronously crashes .NET while pywebview returns the call result.
        if self._titlebar:
            threading.Timer(0.2, self._titlebar.close).start()

    def nav_state(self, state: dict[str, Any]) -> bool:
        """The view of the page (nav/spacemouse.ts), kept for the questions of the SpaceMouse driver."""
        if self._spacemouse is not None:
            self._spacemouse.update_view(state)
        return self._spacemouse is not None and self._spacemouse.connected

    def nav_focus(self, on: bool) -> None:
        if self._spacemouse is not None:
            self._spacemouse.set_focus(on)

    def set_theme(self, name: str) -> None:
        """theme.ts switched theme -> window frame follows + remembered for the next start."""
        try:
            _set_dark_frame(WINDOW_TITLE, name == "dark")
        except Exception:
            log.exception("Setting the frame theme failed")
        try:
            save_theme(name)
        except OSError:
            log.exception("Saving the theme failed")


def _make_spacemouse(get_window: Any) -> Any:
    """SpaceMouse (3DxWare navlib), as in Vulcan Instruct. `start` connects it when the page is there."""
    from .spacemouse import SpaceMouse

    def push(channel: str, data: dict[str, Any]) -> None:
        fn = "apply" if channel == "camera" else "pivot"
        script = f"window.__viNav && window.__viNav.{fn}({json.dumps(data)})"
        webwindow.call_js(get_window(), script, timeout=1.0)

    def hit(origin: Any, direction: Any) -> Any:
        script = (f"window.__viNav ? window.__viNav.hit({json.dumps(list(origin))}, "
                  f"{json.dumps(list(direction))}) : null")
        r = webwindow.call_js(get_window(), script, timeout=1.0)
        return r if isinstance(r, list) and len(r) == 3 else None

    return SpaceMouse(push, hit)


def run(debug: bool = False, file: str = "", from_solidworks: bool = False) -> None:
    """`file`: a project to open, from a double-click in the Explorer. `from_solidworks`: the project of the
    document that is open there (button of the Task Pane)."""
    paths.LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = webwindow.rotate(paths.LOG_DIR / "desktop.log")
    if sys.stdout is None or sys.stderr is None:  # pythonw: no console
        f = open(log_file, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout, sys.stderr = sys.stdout or f, sys.stderr or f
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8")],
    )
    _install_crash_hooks(Path(log_file).parent)
    log.info("Starting %s %s", TITLE, __version__)
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)

    import uvicorn
    import webview

    if not (paths.DIST / "index.html").is_file():
        _error_box(f"UI not built ({paths.DIST}).\nRun VulcanGear.bat /build")
        sys.exit(1)

    from .app import app as fastapi_app
    from .app import startup
    from .store import backup

    startup["solidworks"] = from_solidworks
    if file and Path(file).is_file():
        startup["file"] = str(Path(file).resolve())
    sock = webwindow.local_socket(PORT)
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(fastapi_app, log_config=None, log_level="info"))
    thread = threading.Thread(target=server.run, args=([sock],), name="vgear-server", daemon=True)
    thread.start()
    try:
        _wait_ready(server, thread)
    except RuntimeError as e:
        log.exception("Server failed")
        _error_box(f"{e}\nLog: {log_file}")
        sys.exit(1)

    theme = load_theme()
    api = DesktopApi()
    window = webview.create_window(
        WINDOW_TITLE, url, js_api=api, width=1440, height=900, min_size=(1024, 640),
        maximized=True, background_color=window_background(theme), text_select=True,
    )
    dialogs.set_window(window)
    api._spacemouse = mouse = _make_spacemouse(lambda: window)
    api._guard = guard = webwindow.Guard(window, TITLE, ASK_SAVE, AUTOSAVE)

    # pywebview passes the window only to a parameter literally named `window`.
    def before_show(window: Any) -> None:
        from . import winframe

        api._titlebar = winframe.install(window.native)

    def dwm_theme(window: Any) -> None:  # DWM frame in the saved theme, before the window shows
        try:
            _set_dark_frame(WINDOW_TITLE, theme == "dark", [int(window.native.Handle.ToInt64())])
        except Exception:
            log.exception("Initial DWM frame failed")

    if sys.platform == "win32":
        window.events.before_show += dwm_theme
        # VGEAR_NATIVE_TITLEBAR=1 keeps the Windows caption (if the custom title bar misbehaves)
        if os.environ.get("VGEAR_NATIVE_TITLEBAR") != "1":
            window.events.before_show += before_show
    window.events.shown += lambda: _set_window_icon(WINDOW_TITLE)
    started: list[bool] = []

    def on_loaded() -> None:  # after every load of the page; the driver is connected once
        if started:
            return
        started.append(True)
        try:
            mouse.start()
        except Exception:
            log.exception("SpaceMouse did not start, going on without it")

    window.events.loaded += on_loaded
    try:
        storage = str(paths.CACHE_DIR / "webview")
        webview.start(debug=debug, private_mode=False, storage_path=storage)
    except Exception as e:
        log.exception("Cannot open the window")
        guard.box("runtime", detail=str(e))
        raise
    finally:
        mouse.close()
        server.should_exit = True
        thread.join(timeout=5)
        if guard.finished:
            backup.drop_all()
