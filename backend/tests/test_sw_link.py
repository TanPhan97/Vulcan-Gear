"""What the app says when SOLIDWORKS does not answer. No SOLIDWORKS needed."""

import sys

import pytest

from vulcan_gear import sw_link

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="COM is a part of Windows")


class Server:
    """Late binding turns every failed call into an AttributeError; only `_oleobj_` tells the reason."""

    RevisionNumber = "34.3.2"

    def __init__(self, code: int) -> None:
        self.code = code
        self._oleobj_ = self

    def GetIDsOfNames(self, *_):
        import pythoncom

        if self.code:
            raise pythoncom.com_error(self.code, "refused", None, None)
        return 1


@pytest.mark.parametrize(("code", "text"), [
    (-2147418111, "is busy"), (-2147417846, "is busy"), (-2147023174, "was closed")])
def test_a_refused_call_is_not_a_crash(monkeypatch, code, text):
    monkeypatch.setattr(sw_link, "_active", lambda: Server(code))
    with pytest.raises(sw_link.SolidWorksError, match=text), sw_link.session(start=False) as app:
        app.CloseDoc("x")


def test_own_mistakes_stay_visible(monkeypatch):
    monkeypatch.setattr(sw_link, "_active", lambda: Server(0))
    with pytest.raises(AttributeError), sw_link.session(start=False) as app:
        app.CloseDoc("x")
