"""The desktop window of a web app: it closes without losing work and survives a crashed page.

``Guard`` watches a pywebview window (WinForms + WebView2):

* Closing it with unsaved work asks first, however it is closed (caption button, Alt+F4, taskbar).
  The page shows its own Save / Don't save / Cancel dialog and then calls ``Guard.close``. When it
  does not answer, because it hangs or has crashed, Windows asks instead: the window can always be
  closed. Nothing is asked when Windows shuts down, but a recovery copy is written first.
* When the process behind the page crashes, the page is loaded again. When the browser itself
  crashes, or WebView2 does not start, the user is told and the app ends instead of showing an
  empty window.

* A 3D view comes back every time the graphics driver was reset.
* The page keeps its settings: the browser stores them per address, see ``local_socket``.

``Guard.finished`` is True after a normal end; only then may the app delete its recovery copies
(see backup.py). The same file in Vulcan Instruct, Studio, Promap and Diagram; change all copies
together.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import socket
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

ANSWER_SECONDS = 5.0  # for the page to show its dialog
RELOADS = 3  # crashes of the page within RELOAD_SECONDS that are answered by loading it again
RELOAD_SECONDS = 120.0
SHUTDOWN_SECONDS = 3.0  # for the recovery copy; Windows ends programs that take longer than 5 s
CLOSE_DELAY = 0.2
PORTS = 10  # windows of one app that keep settings of their own
WEBGL_FLAG = "--disable-domain-blocking-for-3d-apis"

MB_YESNO, MB_DEFBUTTON2, MB_SETFOREGROUND = 0x4, 0x100, 0x10000
MB_ICONERROR, MB_ICONWARNING = 0x10, 0x30
IDYES = 6

TEXTS = {
    "en": {
        "hung": "{title} does not respond and has unsaved changes. Close it anyway?\n\n"
        "The last autosave copy, if there is one, is offered at the next start.",
        "crashed": "The window of {title} has crashed and has to close.\n\n"
        "The last autosave copy of unsaved work, if there is one, is offered at the next start.",
        "runtime": "{title} cannot show its window. It needs the Microsoft Edge WebView2 Runtime, "
        "which is part of an up-to-date Windows 10 or 11.",
    },
    "vi": {
        "hung": "{title} không phản hồi và còn thay đổi chưa lưu. Vẫn đóng?\n\n"
        "Bản autosave gần nhất (nếu có) sẽ được đề nghị khôi phục ở lần mở sau.",
        "crashed": "Cửa sổ {title} gặp lỗi và phải đóng.\n\n"
        "Bản autosave gần nhất của phần chưa lưu (nếu có) sẽ được đề nghị khôi phục ở lần mở sau.",
        "runtime": "{title} không hiển thị được cửa sổ. Phần mềm cần Microsoft Edge WebView2 "
        "Runtime, có sẵn trên Windows 10 hoặc 11 đã cập nhật.",
    },
}


def system_lang() -> str:
    """Language of the messages until the page reports the one it shows."""
    if sys.platform == "win32":
        import ctypes

        if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x2A:  # LANG_VIETNAMESE
            return "vi"
    return "en"


def rotate(log_file: Path, limit: int = 2_000_000) -> Path:
    """Start a new log file when the old one is over `limit` bytes; the last full one is kept."""
    with contextlib.suppress(OSError):  # no file yet, or in use by another window
        if log_file.stat().st_size > limit:
            os.replace(log_file, log_file.with_name(log_file.name + ".1"))
    return log_file


def local_socket(first: int) -> socket.socket:
    """Socket on this computer for the server of the page, on the first free port from `first` on.

    The browser stores what the page keeps (language, theme, layout, open documents) per address.
    On a port that changes with every start all of that would be lost each time.
    """
    for port in [*range(first, first + PORTS), 0]:  # 0: any port, better than no window
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", port))
            return s
        except OSError:  # a second window, or another program
            s.close()
    raise OSError("No free port")  # pragma: no cover - port 0 always finds one


def on_gui(window: Any, call: Callable[[], object]) -> None:
    """Run `call` on the GUI thread, without waiting for it."""
    from System import Action  # .NET, loaded by pywebview

    def run() -> None:
        try:
            call()
        except Exception:  # would end up in a .NET error dialog
            log.exception("GUI call failed")

    window.native.BeginInvoke(Action(run))


def call_js(window: Any, script: str, timeout: float = ANSWER_SECONDS) -> Any:
    """Value of the JavaScript expression `script`; None when it fails or does not answer in time.

    pywebview's evaluate_js waits forever when the page crashes meanwhile. Not for the GUI thread.
    """
    done = threading.Event()
    answer: list[Any] = []

    def finished(task: Any) -> None:
        try:
            answer.append(json.loads(task.Result))
        except Exception:
            log.info("the page did not answer")
        finally:
            done.set()

    def start() -> None:
        from System import Action, String
        from System.Threading.Tasks import Task

        task = window.native.browser.webview.ExecuteScriptAsync(script)
        task.ContinueWith(Action[Task[String]](finished))

    try:
        on_gui(window, start)
    except Exception:  # the window is gone
        log.info("no window to ask", exc_info=True)
        return None
    done.wait(timeout)
    return answer[0] if answer else None


def pump(done: Callable[[], bool], seconds: float) -> None:
    """GUI thread: keeps the window working, which its page needs, until `done()`."""
    from System.Windows.Forms import Application

    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        Application.DoEvents()
        time.sleep(0.01)


def allow_webgl_after_resets() -> None:
    """Two resets of the graphics driver within two minutes, and the browser gives a page no new 3D
    view until the app is started again. That protects a computer from websites; here the page is
    the app itself. Has to be called before WebView2 starts."""
    args = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    if WEBGL_FLAG not in args:
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = f"{args} {WEBGL_FLAG}".strip()


class Guard:
    """See the module text. Create it between ``create_window`` and ``webview.start``.

    `ask`: JavaScript expression that makes the page show its save dialog and is true when it does.
    `autosave`: writes the recovery copies when Windows shuts down. Either a function, or a
    JavaScript expression after which the page calls ``Guard.copied``.
    """

    def __init__(
        self, window: Any, title: str, ask: str, autosave: str | Callable[[], object] = ""
    ) -> None:
        self.window = window
        self.title = title
        self.ask = ask
        self.autosave = autosave
        self.lang = system_lang()
        self.dirty = False
        self.finished = False
        self.failed = False
        self._agreed = False
        self._asking = threading.Lock()
        self._copied = threading.Event()
        self._crashes: list[float] = []
        self._hwnd = 0
        allow_webgl_after_resets()
        window.events.before_show += self._hook

    # ------------------------------------------------------------------ for the page (js_api)
    def report(self, dirty: bool, lang: str = "") -> None:
        """The page tells whether it holds unsaved work and which language it shows."""
        self.dirty = bool(dirty)
        if lang in TEXTS:
            self.lang = lang

    def copied(self) -> None:
        """The page has written its recovery copies."""
        self._copied.set()

    def close(self) -> None:
        """Close without asking (again).

        A little later: the page still waits for the result of the js_api call that leads here, and
        .NET crashes when the window is gone by then."""
        self._agreed = True
        threading.Timer(CLOSE_DELAY, self.window.destroy).start()

    # ------------------------------------------------------------------ window events (GUI thread)
    def _hook(self) -> None:
        form = self.window.native
        self._hwnd = int(form.Handle.ToInt64())
        form.FormClosing += self._on_closing
        view = getattr(getattr(form, "browser", None), "webview", None)
        if hasattr(view, "CoreWebView2InitializationCompleted"):
            view.CoreWebView2InitializationCompleted += self._on_ready
        else:  # pywebview fell back to Internet Explorer, which cannot show the page
            self._give_up("runtime")

    def _on_ready(self, sender: Any, args: Any) -> None:
        if args.IsSuccess:
            sender.CoreWebView2.ProcessFailed += self._on_process_failed
        else:
            self._give_up("runtime", str(args.InitializationException))

    def _on_closing(self, _sender: Any, args: Any) -> None:
        self.finished = False  # the last time it did not close (another program kept Windows on)
        if args.Cancel:
            return
        if not self.dirty or self._agreed:
            self.finished = not self.failed
        elif str(args.CloseReason) == "WindowsShutDown":  # any other WM_CLOSE: TaskManagerClosing
            self._copy_work()
        else:
            args.Cancel = True
            threading.Thread(target=self._ask_page, name="close-question", daemon=True).start()

    def _copy_work(self) -> None:
        """Windows shuts down and waits for no dialog: the next start offers the unsaved work."""
        log.warning("Windows shuts down while work is unsaved")
        try:
            if callable(self.autosave):
                self.autosave()
            elif self.autosave:
                self._copied.clear()
                self.window.native.browser.webview.ExecuteScriptAsync(self.autosave)
                pump(self._copied.is_set, SHUTDOWN_SECONDS)
        except Exception:
            log.exception("No recovery copy at shutdown")

    def _on_process_failed(self, sender: Any, args: Any) -> None:
        kind = str(args.ProcessFailedKind)
        log.error("WebView2 process failed: %s", kind)
        if kind == "BrowserProcessExited":
            self._give_up("crashed")
        elif kind == "RenderProcessExited":
            now = time.monotonic()
            self._crashes = [t for t in self._crashes if now - t < RELOAD_SECONDS] + [now]
            if len(self._crashes) > RELOADS:
                self._give_up("crashed")
            else:
                on_gui(self.window, sender.Reload)
        # WebView2 itself starts its other processes (GPU, utilities) again

    # ------------------------------------------------------------------ questions
    def _ask_page(self) -> None:
        if not self._asking.acquire(blocking=False):
            return  # already asking
        try:
            if call_js(self.window, self.ask) is True:
                return
            if self.box("hung", MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) == IDYES:
                self.failed = True  # nothing was decided about the unsaved work: its copy stays
                self.close()
        finally:
            self._asking.release()

    def _give_up(self, kind: str, detail: str = "") -> None:
        if self.failed:
            return
        self.failed = True

        def tell() -> None:
            self.box(kind, detail=detail)
            self.close()

        threading.Thread(target=tell, name="window-failed", daemon=True).start()

    def box(self, kind: str, flags: int = MB_ICONERROR, detail: str = "") -> int:
        """Windows message box over the window; returns the button."""
        log.error("message box: %s %s", kind, detail)
        text = TEXTS[self.lang][kind].format(title=self.title)
        if detail:
            text += "\n\n" + detail.strip().splitlines()[0][:300]
        if sys.platform != "win32":
            print(text, file=sys.stderr)
            return 0
        import ctypes

        return int(
            ctypes.windll.user32.MessageBoxW(self._hwnd, text, self.title, flags | MB_SETFOREGROUND)
        )
