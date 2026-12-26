"""Closing the desktop window with unsaved work, crashed pages and missing WebView2 (webwindow.py).

The window, form and WebView2 objects are stand-ins with the members that webwindow uses."""

import time
from types import SimpleNamespace

import pytest

from vulcan_gear import webwindow


class Event(list):
    """`+=` like a pywebview or .NET event."""

    def __iadd__(self, handler):
        self.append(handler)
        return self

    def fire(self, *args):
        for handler in self:
            handler(*args)


@pytest.fixture
def desk(monkeypatch):
    """A window with a guard, and everything the guard did to it."""
    view = SimpleNamespace(
        CoreWebView2InitializationCompleted=Event(), reloads=[], ExecuteScriptAsync=None
    )
    core = SimpleNamespace(ProcessFailed=Event(), Reload=lambda: view.reloads.append(1))
    form = SimpleNamespace(
        Handle=SimpleNamespace(ToInt64=lambda: 1234),
        FormClosing=Event(),
        browser=SimpleNamespace(webview=view),
    )
    window = SimpleNamespace(native=form, events=SimpleNamespace(before_show=Event()), destroyed=[])
    window.destroy = lambda: window.destroyed.append(1)
    d = SimpleNamespace(window=window, view=view, core=core, asked=[], boxes=[])
    d.answer, d.button = True, 0
    monkeypatch.setenv("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    monkeypatch.setattr(webwindow, "CLOSE_DELAY", 0.0)
    monkeypatch.setattr(webwindow, "on_gui", lambda _w, call: call())
    monkeypatch.setattr(webwindow, "call_js", lambda _w, js: d.asked.append(js) or d.answer)

    def box(kind, flags=0, detail=""):
        d.boxes.append(kind)
        return d.button

    d.guard = webwindow.Guard(window, "Vulcan Test", "ask()")
    d.guard.box = box
    window.events.before_show.fire()

    def close(reason="UserClosing", cancel=False):
        args = SimpleNamespace(CloseReason=reason, Cancel=cancel)
        form.FormClosing.fire(form, args)
        return not args.Cancel

    d.close = close
    d.ready = lambda ok=True: view.CoreWebView2InitializationCompleted.fire(
        SimpleNamespace(CoreWebView2=core),
        SimpleNamespace(IsSuccess=ok, InitializationException="0x80004005"),
    )
    d.fail = lambda kind: core.ProcessFailed.fire(core, SimpleNamespace(ProcessFailedKind=kind))
    return d


def wait(condition):
    end = time.monotonic() + 5
    while not condition() and time.monotonic() < end:
        time.sleep(0.005)
    return condition()


def test_nothing_unsaved_closes_at_once(desk):
    assert desk.close()
    assert desk.guard.finished
    assert desk.asked == []


@pytest.mark.parametrize("reason", ["UserClosing", "TaskManagerClosing"])
def test_unsaved_work_asks_the_page_then_closes(desk, reason):
    """Alt+F4, and the plain WM_CLOSE of the title bar, which WinForms reports as the other."""
    desk.guard.report(True, "vi")
    assert not desk.close(reason)
    assert wait(lambda: desk.asked == ["ask()"])
    assert desk.boxes == [] and desk.window.destroyed == []
    desk.guard.close()  # the page's answer: saved, or don't save
    assert wait(lambda: desk.window.destroyed)
    assert desk.close()
    assert desk.guard.finished


def test_work_saved_meanwhile_is_not_asked_for(desk):
    desk.guard.report(True)
    desk.guard.report(False)
    assert desk.close()


@pytest.mark.parametrize("answer", [None, False])
def test_a_page_that_does_not_answer_can_be_closed(desk, answer):
    desk.answer = answer
    desk.guard.report(True)
    desk.close()
    assert wait(lambda: desk.boxes == ["hung"])
    time.sleep(0.05)
    assert desk.window.destroyed == []  # answered No

    desk.button = webwindow.IDYES
    desk.close()
    assert wait(lambda: desk.window.destroyed)
    assert desk.close()
    assert not desk.guard.finished  # nothing was decided: the recovery copy stays


def test_shutting_down_windows_is_never_held_up(desk):
    desk.guard.report(True)
    assert desk.close("WindowsShutDown")
    assert not desk.guard.finished
    assert desk.asked == []


def test_shutting_down_windows_writes_a_recovery_copy_first(desk, monkeypatch):
    pumped = []
    monkeypatch.setattr(webwindow, "pump", lambda done, _seconds: pumped.append(done()))
    desk.view.ExecuteScriptAsync = lambda js: desk.asked.append(js) or desk.guard.copied()
    desk.guard.autosave = "copy()"
    assert desk.close("WindowsShutDown")  # nothing unsaved
    assert desk.asked == [] and desk.guard.finished

    desk.guard.report(True)
    assert desk.close("WindowsShutDown")
    assert desk.asked == ["copy()"] and pumped == [True]
    desk.view.ExecuteScriptAsync = None  # the page is dead: closes all the same
    assert desk.close("WindowsShutDown")

    desk.guard.autosave = lambda: desk.asked.append("python")
    assert desk.close("WindowsShutDown")
    assert desk.asked == ["copy()", "python"]
    assert not desk.guard.finished


def test_a_crashed_page_is_loaded_again_but_not_forever(desk):
    desk.ready()
    for _ in range(webwindow.RELOADS):
        desk.fail("RenderProcessExited")
    assert len(desk.view.reloads) == webwindow.RELOADS
    assert desk.boxes == []
    desk.fail("RenderProcessExited")
    assert wait(lambda: desk.window.destroyed)
    assert desk.boxes == ["crashed"]
    assert len(desk.view.reloads) == webwindow.RELOADS


def test_a_crashed_browser_ends_the_app_and_says_so_once(desk):
    desk.ready()
    desk.guard.report(True)
    desk.fail("BrowserProcessExited")
    desk.fail("BrowserProcessExited")
    assert wait(lambda: desk.window.destroyed)
    assert desk.boxes == ["crashed"]
    assert desk.close()
    assert not desk.guard.finished


def test_other_webview_processes_are_left_to_webview(desk):
    desk.ready()
    desk.fail("GpuProcessExited")
    assert desk.view.reloads == [] and desk.boxes == []


def test_webview_that_does_not_start_is_reported(desk):
    desk.ready(ok=False)
    assert wait(lambda: desk.window.destroyed)
    assert desk.boxes == ["runtime"]


def test_missing_webview_is_reported(monkeypatch):
    window = SimpleNamespace(
        native=SimpleNamespace(
            Handle=SimpleNamespace(ToInt64=lambda: 1),
            FormClosing=Event(),
            browser=SimpleNamespace(webview=object()),  # Internet Explorer control
        ),
        events=SimpleNamespace(before_show=Event()),
    )
    given_up = []
    monkeypatch.setattr(
        webwindow.Guard, "_give_up", lambda _s, kind, detail="": given_up.append(kind)
    )
    webwindow.Guard(window, "Vulcan Test", "ask()")
    window.events.before_show.fire()
    assert given_up == ["runtime"]


def test_the_3d_view_may_come_back_after_every_driver_reset(monkeypatch):
    monkeypatch.setenv("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--mine")
    for _ in range(2):
        webwindow.allow_webgl_after_resets()
    args = webwindow.os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"]
    assert args == f"--mine {webwindow.WEBGL_FLAG}"


def test_messages_exist_in_both_languages():
    assert webwindow.TEXTS["en"].keys() == webwindow.TEXTS["vi"].keys()
    assert webwindow.system_lang() in webwindow.TEXTS


def test_the_page_has_the_same_address_at_every_start():
    with webwindow.local_socket(47600) as first:
        port = first.getsockname()[1]
        assert first.getsockname()[0] == "127.0.0.1"
        assert port in range(47600, 47600 + webwindow.PORTS)
        with webwindow.local_socket(port) as second_window:
            assert second_window.getsockname()[1] != port
    with webwindow.local_socket(47600) as again:
        assert again.getsockname()[1] == port


def test_a_window_opens_when_all_its_ports_are_taken(monkeypatch):
    monkeypatch.setattr(webwindow, "PORTS", 1)
    with webwindow.local_socket(47620) as a, webwindow.local_socket(47620) as b:
        assert a.getsockname()[1] != b.getsockname()[1] > 0


def test_a_big_log_file_starts_anew(tmp_path):
    f = tmp_path / "desktop.log"
    assert webwindow.rotate(f) == f  # no file yet
    f.write_bytes(b"x" * 100)
    webwindow.rotate(f, 100)
    assert f.exists()
    webwindow.rotate(f, 99)
    assert not f.exists()
    assert (tmp_path / "desktop.log.1").stat().st_size == 100
