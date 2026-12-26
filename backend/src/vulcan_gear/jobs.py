"""The one SOLIDWORKS build that may run: started by the page, which then asks how far it is."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from .sw_build import Cancelled, Report, Result
from .sw_link import SolidWorksError
from .tooth import GearError

log = logging.getLogger(__name__)


class Job:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._state: dict[str, Any] = {"running": False, "step": None, "error": None, "result": None}

    @property
    def state(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def cancel(self) -> None:
        """Ends the build before its next step; what is finished stays open in SOLIDWORKS."""
        self._cancel.set()

    def start(self, work: Callable[[Report], Result]) -> bool:
        with self._lock:
            if self._state["running"]:
                return False
            self._cancel.clear()
            self._state = {"running": True, "step": None, "error": None, "result": None}
        threading.Thread(target=self._run, args=(work,), name="sw-build", daemon=True).start()
        return True

    def _set(self, **change: Any) -> None:
        with self._lock:
            self._state |= change

    def _run(self, work: Callable[[Report], Result]) -> None:
        def report(text: str, values: dict[str, Any]) -> None:
            if self._cancel.is_set():
                raise Cancelled
            self._set(step={"text": text, "vars": values})

        try:
            r = work(report)
        except (SolidWorksError, GearError) as e:
            log.warning("SOLIDWORKS build: %s", e)
            self._set(running=False, error={"text": e.text, "vars": e.vars})
        except Exception as e:
            log.exception("SOLIDWORKS build failed")
            text = "SOLIDWORKS reported an error: {error}"
            self._set(running=False, error={"text": text, "vars": {"error": str(e)}})
        else:
            parts = [{"title": b.title, "path": b.path, "volume": b.volume, "deviation": b.deviation, "key": b.key}
                     for b in r.parts]
            result = {"parts": parts, "assembly": r.assembly, "warnings": r.warnings,
                      "links": {"folder": r.folder, "parts": {b.key: b.path for b in r.parts if b.path},
                                "assembly": r.assembly}}
            self._set(running=False, result=result)


job = Job()
