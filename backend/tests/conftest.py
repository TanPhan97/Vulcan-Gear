"""Test set-up: a throw-away user data folder, and the host name of Starlette's TestClient."""

import os
import shutil
import tempfile

_DATA = tempfile.mkdtemp(prefix="vulcan_gear_test_")
os.environ["VGEAR_DATA_DIR"] = _DATA  # before the app is imported

from pathlib import Path  # noqa: E402

from vulcan_gear import addin, localweb  # noqa: E402

localweb.LOCAL_HOSTS.add("testserver")
addin.DLL = Path(_DATA) / "none.dll"  # no test may load the add-in into the user's SOLIDWORKS


def pytest_sessionfinish() -> None:
    shutil.rmtree(_DATA, ignore_errors=True)
