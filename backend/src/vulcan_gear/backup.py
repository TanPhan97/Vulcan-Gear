"""Autosave and backup of project files: crash recovery copies and a version history.

Two safety nets next to the user's own saves. Both are best effort: a failure is logged and shown in
the settings (``last_error``), and never blocks or breaks a save.

Version history (``version``)
    The app hands a project file over when it opens it and after every successful save. A copy goes
    to ``<backup folder>/<name>~<id>/<name> 2026-12-24 16-25-30.ext``. The backup folder is a user
    setting (another drive, a synced folder...). The newest ``keep`` versions stay, and the last
    version of each day for ``KEEP_DAYS`` days. The copy is taken at once into a local staging
    folder and moved on by a background thread, so a slow or missing drive never holds up a save;
    when the backup folder cannot be written, the copy goes to the default folder instead.

Recovery copies (``autosave``)
    Every few minutes the app writes unsaved work to ``<local>/autosave`` and deletes the copy when
    the work is saved or discarded. A copy whose process is gone was therefore left by a crash:
    ``recoverable`` lists it at the next start. These copies stay on the local disk, so starting the
    app never waits for a network drive.

Settings are kept in ``<local>/backup.json``. Standard library only.
This file is the same in the six Vulcan Python apps (FEA, Instruct, Plastic, Studio, Diagram and
Promap); change all copies together.
"""

from __future__ import annotations

import atexit
import contextlib
import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger(__name__)

KEEP_DAYS = 30  # the last version of a day outlives `keep` for this long
MAX_BYTES = 2 * 1024**3  # largest history of one file; its two newest versions always stay
MINUTES_RANGE = (1, 120)
KEEP_RANGE = (1, 200)
STAMP = "%Y-%m-%d %H-%M-%S"
_VERSION_RE = re.compile(r"^.+ (\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2})$")
_SOURCE = "source.json"
_META = ".recovery.json"


class FolderError(ValueError):
    """The chosen backup folder cannot be used. `code`: "absolute" or "write"."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Settings:
    autosave: bool = True  # recovery copies of unsaved work
    minutes: int = 5  # between two recovery copies
    versions: bool = True  # version history of saved files
    keep: int = 20  # newest versions kept per file
    folder: str = ""  # backup folder; "" = the default one

    @classmethod
    def from_dict(cls, data: object) -> Settings:
        """Settings from untrusted JSON: unknown keys and wrong types fall back to the defaults."""
        d = data if isinstance(data, dict) else {}
        out = {}
        for f in fields(cls):
            v, default = d.get(f.name), f.default
            if isinstance(default, bool):
                out[f.name] = v if isinstance(v, bool) else default
            elif isinstance(default, int):
                ok = isinstance(v, int | float) and not isinstance(v, bool) and v == v
                lo, hi = MINUTES_RANGE if f.name == "minutes" else KEEP_RANGE
                out[f.name] = int(min(max(v, lo), hi)) if ok else default
            else:
                out[f.name] = v.strip() if isinstance(v, str) else default
        return cls(**out)


@dataclass(frozen=True)
class Version:
    path: Path
    time: datetime
    size: int

    def to_dict(self) -> dict:
        return {
            "path": str(self.path),
            "time": self.time.isoformat(timespec="seconds"),
            "size": self.size,
        }


@dataclass
class _Pending:
    stage: Path
    source: Path
    name: str
    due: float


def check_folder(text: str) -> Path:
    """The folder that `text` names, created when missing. FolderError when it cannot hold files."""
    p = Path(os.path.expandvars(text.strip().strip('"'))).expanduser()
    if not p.is_absolute():
        raise FolderError("absolute", f"Not a full folder path: {text}")
    try:
        p.mkdir(parents=True, exist_ok=True)
        probe = p / f".vulcan-write-test-{os.getpid()}"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as e:
        raise FolderError("write", f"Cannot write to {p}: {e.strerror or e}") from e
    return p


def _safe(name: str) -> str:
    """`name` as a file name part (no path separators, control characters or trailing dots)."""
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name)).strip(" .")
    return s[:80].rstrip(" .") or "project"


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _same_content(a: Path, b: Path) -> bool:
    """Equal size and time = copies of one save, without reading them (they can be large and on the
    network). A time in whole seconds proves nothing: FAT drives have no finer one."""
    try:
        x, y = a.stat(), b.stat()
        if x.st_size != y.st_size:
            return False
        exact = x.st_mtime_ns == y.st_mtime_ns and x.st_mtime_ns % 1_000_000_000
        return bool(exact) or _digest(a) == _digest(b)
    except OSError:
        return False


def _process_start(pid: int) -> int | None:
    """Start time of the running process `pid` (0 when unknown), or None when it does not run."""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return None
        except OSError:
            return 0
        return 0
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    handle = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return 0 if ctypes.get_last_error() == 5 else None  # access denied: it does run
    try:
        code = wintypes.DWORD()
        if k.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != 259:  # STILL_ACTIVE
            return None
        times = [wintypes.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            return 0
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        k.CloseHandle(handle)


def _session_alive(session: str) -> bool:
    m = re.fullmatch(r"(\d+)-(\d+)", session)
    if not m or m[1] == "0":  # 0: see Backup.abandon
        return False
    started = _process_start(int(m[1]))
    return started is not None and (started == 0 or int(m[2]) in (0, started))


class Backup:
    """Autosave and version history of one app. Thread-safe."""

    def __init__(self, app_name: str, local_dir: str | Path) -> None:
        self.app_name = app_name
        self.local = Path(local_dir)
        self.default_root = self.local / "backup"
        self.autosave_dir = self.local / "autosave"
        self.last_error = ""
        self.session = f"{os.getpid()}-{_process_start(os.getpid()) or 0}"
        self._file = self.local / "backup.json"
        self._staging = self.local / "backup-staging"
        self._cond = threading.Condition(threading.RLock())
        self._queue: dict[str, _Pending] = {}
        self._published: dict[str, float] = {}
        self._dropped: dict[str, int] = {}
        self._active = False
        self._flushing = 0
        self._thread: threading.Thread | None = None
        self._settings = Settings()
        self._stamp = 0

    # ------------------------------------------------------------------ settings
    @property
    def settings(self) -> Settings:
        """Another window or the MCP server of the app may have changed them."""
        with contextlib.suppress(OSError):
            stamp = self._file.stat().st_mtime_ns
            if stamp != self._stamp and (data := _read_json(self._file)):
                self._stamp, self._settings = stamp, Settings.from_dict(data)
        return self._settings

    def update(self, **changes: object) -> Settings:
        """Change and store settings. A new folder is created and tested first (FolderError)."""
        old = self.settings
        new = Settings.from_dict({**asdict(old), **changes})
        if new.folder and new.folder != old.folder:
            new = Settings.from_dict({**asdict(new), "folder": str(check_folder(new.folder))})
        _write_json(self._file, asdict(new))
        self._settings = new
        self.last_error = ""
        return new

    def root(self) -> Path:
        """Where the version history goes: a subfolder of the user's folder, or the default one."""
        folder = self.settings.folder
        return Path(folder) / _safe(self.app_name) if folder else self.default_root

    def status(self) -> dict:
        """Settings and folders for a settings page."""
        return {
            **asdict(self.settings),
            "root": str(self.root()),
            "default_root": str(self.default_root),
            "autosave_dir": str(self.autosave_dir),
            "last_error": self.last_error,
        }

    # ------------------------------------------------------------------ version history
    @staticmethod
    def key(path: str | Path, name: str = "") -> str:
        """Name of the history folder of the file `path` (see `projects`)."""
        full = os.path.normcase(os.path.abspath(path))
        return f"{_safe(name or Path(path).stem)}~{hashlib.sha1(full.encode()).hexdigest()[:8]}"

    def version(self, path: str | Path, name: str = "", every: float = 0.0) -> bool:
        """Add the file `path`, just opened or saved, to its version history (in the background).

        `name` replaces the file's stem in the history. `every`: for apps that save by themselves,
        the least seconds between two versions; the newest state waits its turn. A file equal to
        its newest version is not copied again. False when backups are off or the copy failed.
        """
        src = Path(path)
        if not self.settings.versions or self.owns(src):
            return False
        key = self.key(src, name)
        stage = self._staging / f"{self.session}__{key}{src.suffix}"
        try:
            with self._cond:
                self._staging.mkdir(parents=True, exist_ok=True)
                part = stage.with_name(stage.name + ".part")
                shutil.copy2(src, part)
                os.replace(part, stage)
                now, last = time.monotonic(), self._published.get(key)
                due = now if last is None else max(now, last + every)
                self._queue[key] = _Pending(stage, src, name or src.stem, due)
                if self._thread is None:
                    self._sweep_staging()
                    self._thread = threading.Thread(target=self._run, name="backup", daemon=True)
                    self._thread.start()
                    atexit.register(self.flush, 8.0)
                self._cond.notify_all()
            return True
        except (OSError, RuntimeError) as e:  # RuntimeError: no new thread while Python shuts down
            self.fail(f"{src}: {e}")
            return False

    def flush(self, timeout: float = 10.0) -> bool:
        """Finish the waiting copies now (app exit). True when none is left."""
        end = time.monotonic() + timeout
        with self._cond:
            self._flushing += 1
            self._cond.notify_all()
            try:
                while self._queue or self._active:
                    left = end - time.monotonic()
                    if left <= 0:
                        return False
                    self._cond.wait(left)
                return True
            finally:
                self._flushing -= 1

    def versions(self, path: str | Path, name: str = "") -> list[Version]:
        """History of the file `path`, newest first."""
        return self.versions_of(self.key(Path(path), name))

    def versions_of(self, key: str) -> list[Version]:
        """History stored under `key` (see `projects`), newest first."""
        if key != _safe(key):  # never leaves the backup folder
            return []
        found = self._scan(self.root() / key)
        if self.root() != self.default_root:
            names = {v.path.name: v for v in found}
            for v in self._scan(self.default_root / key):
                # the same copy in both folders is one version, another state of that second is not
                if v.path.name not in names or not _same_content(names[v.path.name].path, v.path):
                    found.append(v)
        return sorted(found, key=lambda v: v.time, reverse=True)

    def projects(self) -> list[dict]:
        """Every file that has a history: key, name, source path, number and time of versions."""
        keys: dict[str, str] = {}
        for root in {self.root(), self.default_root}:
            with contextlib.suppress(OSError):
                for d in root.iterdir():
                    if "~" in d.name and d.is_dir():
                        source = _read_json(d / _SOURCE).get("path")
                        keys[d.name] = str(source or keys.get(d.name, ""))
        out = []
        for key, source in keys.items():
            if vs := self.versions_of(key):
                out.append(
                    {
                        "key": key,
                        "name": key.rpartition("~")[0],
                        "source": source,
                        "count": len(vs),
                        "time": vs[0].time.isoformat(timespec="seconds"),
                    }
                )
        return sorted(out, key=lambda p: p["time"], reverse=True)

    def owns(self, path: str | Path) -> bool:
        """True for a version, a recovery copy and any other file inside the backup folders.

        By name, without disk access. The copies are known by their own names too, because the
        same folder has several paths: mapped drive, link, short 8.3 name."""
        p = Path(path)
        if _VERSION_RE.match(p.stem) and re.fullmatch(r".+~[0-9a-f]{8}", p.parent.name):
            return True
        if p.parent.name == self.autosave_dir.name and re.match(r"\d+-\d+__", p.name):
            return True

        def norm(p: str | Path) -> str:
            return os.path.normcase(os.path.abspath(p))

        roots = (self.root(), self.default_root, self.autosave_dir)
        return any(norm(path).startswith(norm(r) + os.sep) for r in roots)

    @staticmethod
    def _scan(folder: Path) -> list[Version]:
        """Versions in one history folder, newest first. Any other file in it is ignored."""
        out = []
        with contextlib.suppress(OSError), os.scandir(folder) as it:
            for e in it:
                m = _VERSION_RE.match(os.path.splitext(e.name)[0])
                if not m or not e.is_file():
                    continue
                with contextlib.suppress(OSError, ValueError):
                    when = datetime.strptime(m[1], STAMP)
                    out.append(Version(Path(e.path), when, e.stat().st_size))
        return sorted(out, key=lambda v: v.time, reverse=True)

    def _run(self) -> None:
        while True:
            with self._cond:
                while True:
                    now = time.monotonic()
                    ready = [k for k, p in self._queue.items() if self._flushing or p.due <= now]
                    if ready:
                        break
                    due = min((p.due for p in self._queue.values()), default=None)
                    self._cond.wait(None if due is None else due - now)
                key = ready[0]
                p = self._queue.pop(key)
                self._active = True
            try:
                self._publish(key, p)
            except Exception as e:  # the thread must survive whatever a drive does
                self.fail(f"{p.source}: {e}")
            finally:
                with self._cond:
                    self._published[key] = time.monotonic()
                    self._active = False
                    self._cond.notify_all()

    def _publish(self, key: str, p: _Pending) -> None:
        with self._cond:  # the staged file is ours now; the next version() stages a new one
            work = p.stage.with_name(p.stage.name + ".out")
            os.replace(p.stage, work)
        try:
            roots = [self.root()]
            if roots[0] != self.default_root:
                roots.append(self.default_root)
            for root in roots:
                try:
                    self._store(root / key, work, p)
                except OSError as e:
                    self.fail(f"{root}: {e.strerror or e}")
                else:
                    if root is roots[0]:
                        self.last_error = ""
                    break
        finally:
            work.unlink(missing_ok=True)

    def _store(self, folder: Path, work: Path, p: _Pending) -> None:
        st, digest = work.stat(), _digest(work)
        found = self._scan(folder)
        when = datetime.fromtimestamp(st.st_mtime).replace(microsecond=0)
        while True:
            same_time = [v for v in found if v.time == when]
            for v in found[:1] + same_time:
                if v.size == st.st_size and _digest(v.path) == digest:
                    return
            if not same_time:
                break
            when += timedelta(seconds=1)  # saved twice within a second: both stay
        file_name = f"{_safe(p.name)} {when.strftime(STAMP)}{p.source.suffix}"
        folder.mkdir(parents=True, exist_ok=True)
        part = folder / f"{file_name}.part"
        try:
            shutil.copy2(work, part)
            os.replace(part, folder / file_name)
        finally:
            part.unlink(missing_ok=True)
        if not (folder / _SOURCE).is_file():
            _write_json(folder / _SOURCE, {"path": os.path.abspath(p.source)})
        self._prune(folder)

    def _prune(self, folder: Path) -> None:
        """Drop versions beyond the limits (only files this module named)."""
        found = self._scan(folder)
        oldest = datetime.now() - timedelta(days=KEEP_DAYS)
        days, total = set(), 0
        for i, v in enumerate(found):
            last_of_day = v.time.date() not in days
            days.add(v.time.date())
            wanted = i < self.settings.keep or (last_of_day and v.time >= oldest)
            if wanted and (i < 2 or total + v.size <= MAX_BYTES):
                total += v.size
                continue
            with contextlib.suppress(OSError):
                v.path.unlink()

    def _sweep_staging(self) -> None:
        """Staged copies of ended sessions: the saved files themselves are still there."""
        for f in self._staging.iterdir():
            session = f.name.partition("__")[0]
            if session != self.session and not _session_alive(session):
                with contextlib.suppress(OSError):
                    f.unlink()

    def fail(self, message: str) -> None:
        """Remember and log a problem; `last_error` is shown in the settings."""
        self.last_error = message
        log.warning("backup: %s", message)

    # ------------------------------------------------------------------ recovery copies
    def autosave(
        self,
        doc: str,
        name: str,
        source: str | Path | None,
        suffix: str,
        write: Callable[[Path], object],
        turn: tuple | None = None,
    ) -> Path | None:
        """Write a recovery copy of the unsaved document `doc` with ``write(path)``.

        `name` and `source` (the file it was opened from) are shown when it is offered after a
        crash. Returns the copy, or None when it could not be written (the previous one stays) or
        the document was dropped meanwhile (since `turn`, or since this call began).
        """
        base = f"{self.session}__{_safe(doc)}"
        turn = turn or self.turn(doc)
        out = self.autosave_dir / f"{base}{suffix}"
        part = self.autosave_dir / f"{base}.part{suffix}"
        try:
            self.autosave_dir.mkdir(parents=True, exist_ok=True)
            write(part)
            with self._cond:
                if turn != self.turn(doc):
                    return None
                os.replace(part, out)
                meta = {
                    "name": name,
                    "source": str(source) if source else "",
                    "time": datetime.now().isoformat(timespec="seconds"),
                    "file": out.name,
                }
                _write_json(self.autosave_dir / f"{base}{_META}", meta)
            return out
        except Exception as e:  # whatever the writer raises: the user keeps working
            self.fail(f"autosave {name}: {e}")
            return None
        finally:
            with contextlib.suppress(OSError):
                part.unlink(missing_ok=True)

    def turn(self, doc: str) -> tuple:
        """Taken when the content of `doc` is collected and handed to `autosave`, which then writes
        nothing if the document was saved, closed or discarded in between."""
        return self._dropped.get(_safe(doc), 0), self._dropped.get("", 0)

    def drop(self, doc: str) -> None:
        """The document was saved, closed or discarded: its recovery copy is no longer needed."""
        with self._cond:
            self._dropped[_safe(doc)] = self._dropped.get(_safe(doc), 0) + 1
        self._drop_files(f"{self.session}__{_safe(doc)}")

    def drop_all(self) -> None:
        """Normal end of the app: remove every recovery copy of this session."""
        with self._cond:
            self._dropped[""] = self._dropped.get("", 0) + 1
        with contextlib.suppress(OSError):
            for f in list(self.autosave_dir.glob(f"{self.session}__*{_META}")):
                self._drop_files(f.name.removesuffix(_META))

    def abandon(self) -> None:
        """The page that held the documents of this session is gone (it crashed and was loaded
        again): from now on `recoverable` offers its copies, and `drop_all` leaves them alone."""
        with self._cond, contextlib.suppress(OSError):
            for f in list(self.autosave_dir.glob(f"{self.session}__*{_META}")):
                old, meta = f.name.removesuffix(_META), _read_json(f)
                file = self.autosave_dir / Path(str(meta.get("file") or "?")).name
                if not file.name.startswith(f"{old}.") or not file.is_file():
                    continue
                new = f"0-{time.time_ns()}__{old.partition('__')[2]}"
                meta["file"] = new + file.name.removeprefix(old)
                os.replace(file, self.autosave_dir / meta["file"])
                _write_json(self.autosave_dir / f"{new}{_META}", meta)
                f.unlink()

    def recoverable(self) -> list[dict]:
        """Recovery copies left behind by an app that did not close normally, newest first."""
        out = []
        with contextlib.suppress(OSError):
            for f in list(self.autosave_dir.glob(f"*{_META}")):
                base, session = f.name.removesuffix(_META), f.name.partition("__")[0]
                if session == self.session or _session_alive(session):
                    continue
                meta = _read_json(f)
                file = self.autosave_dir / Path(str(meta.get("file") or "?")).name
                if not file.is_file() or not file.name.startswith(f"{base}."):
                    self._drop_files(base)
                    continue
                out.append(
                    {
                        "id": base,
                        "name": str(meta.get("name") or ""),
                        "source": str(meta.get("source") or ""),
                        "time": str(meta.get("time") or ""),
                        "path": str(file),
                    }
                )
        return sorted(out, key=lambda r: r["time"], reverse=True)

    def discard(self, rec_id: str) -> None:
        """Delete a recovery copy listed by `recoverable`."""
        if re.fullmatch(r"\d+-\d+__[^\\/:*?\"<>|]+", rec_id):
            self._drop_files(rec_id)

    def _drop_files(self, base: str) -> None:
        with self._cond, contextlib.suppress(OSError):
            for f in list(self.autosave_dir.iterdir()):
                if f.name.startswith(f"{base}."):
                    with contextlib.suppress(OSError):  # e.g. a copy that is just being written
                        f.unlink()
