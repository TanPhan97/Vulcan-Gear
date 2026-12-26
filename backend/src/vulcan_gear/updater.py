"""Self-update of the installed Windows app from the public release channel.

Channel: GitHub repo ``TanPhan97/vulcan-releases``. Its ``latest.json`` lists, per app, the newest
version and its Inno Setup installer (a GitHub release asset) with sha256::

    {"apps": {"vulcan-studio": {"version": "0.2.0",
                                "url": "https://.../VulcanStudio-Setup-0.2.0.exe",
                                "sha256": "...", "size": 183500000, "notes": "...",
                                "date": "2026-12-20"}}}

Flow, only in the frozen GUI of an installed copy (``unins000.exe`` next to the exe):

1. ``start()`` at startup: a daemon thread reads the manifest; when it lists a newer version it
   downloads the installer to ``%LOCALAPPDATA%\\VulcanUpdates`` (verified by sha256, kept for the
   next start) and asks the user whether to install it when the app closes.
2. ``finish()`` after the main window has closed: if the user said yes, starts the installer
   silently (``/SILENT``: progress window only) once this process has ended. It installs
   over the same folder (same AppId).

Offline, a bad manifest or a failed download never disturb the app: the check simply gives up.
Only HTTPS from GitHub is accepted (``HOSTS``, also after redirects), a manifest from the network
cannot name a local or UNC path, and the installer's sha256 is checked again right before it runs.
Environment: ``VULCAN_UPDATE_URL`` (another manifest URL or a local path) and
``VULCAN_NO_UPDATE=1`` (no check).

This file is the same in the five Vulcan apps (FEA, Instruct, Plastic, Studio, Diagram).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

MANIFEST_URL = "https://raw.githubusercontent.com/TanPhan97/vulcan-releases/main/latest.json"
HOSTS = ("github.com", "githubusercontent.com")  # and their subdomains
TIMEOUT_S = 10
MAX_MANIFEST = 1 << 20
_pending: tuple[Path, str] | None = None  # accepted installer and its sha256
_lock = threading.Lock()


@dataclass
class Release:
    app_id: str
    version: str
    url: str
    sha256: str
    size: int = 0
    notes: str = ""


def parse_version(text: str) -> tuple[int, ...]:
    """'0.10.2' -> (0, 10, 2); a trailing tag ('1.0.0rc1', '1.2-beta') is ignored."""
    parts = []
    for p in str(text).strip().lstrip("vV").split("."):
        m = re.match(r"\d+", p)
        if not m:
            break
        parts.append(int(m.group()))
    return tuple(parts) or (0,)


def is_newer(candidate: str, current: str) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def _remote(url: str) -> bool:
    """True for a URL (anything but a local path or file:///...)."""
    return "://" in url and not url.lower().startswith("file:///")


def _trusted(url: str) -> bool:
    """HTTPS to GitHub, where the release channel lives."""
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in HOSTS)


def _open(url: str, timeout: float):
    """Open a channel URL; ValueError when it is, or redirects to, anything but trusted HTTPS."""
    if not _trusted(url):
        raise ValueError(f"not a release channel address: {url}")
    headers = {"User-Agent": "vulcan-updater", "Cache-Control": "no-cache"}
    r = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)
    if not _trusted(r.geturl()):
        r.close()
        raise ValueError(f"redirected outside the release channel: {r.geturl()}")
    return r


def _read(url: str) -> bytes:
    if _remote(url):
        with _open(url, TIMEOUT_S) as r:
            return r.read(MAX_MANIFEST)
    return Path(url.removeprefix("file:///")).read_bytes()


def check(app_id: str, current: str, manifest_url: str | None = None) -> Release | None:
    """Newest release of `app_id` when it is newer than `current`, else None."""
    manifest = manifest_url or os.environ.get("VULCAN_UPDATE_URL") or MANIFEST_URL
    data = json.loads(_read(manifest))
    e = (data.get("apps") or {}).get(app_id)
    if (
        not e
        or not e.get("url")
        or not e.get("sha256")
        or not is_newer(e.get("version", ""), current)
    ):
        return None
    if _remote(manifest) and not _trusted(str(e["url"])):  # e.g. a UNC path to someone's share
        raise ValueError(f"not a release channel address: {e['url']}")
    return Release(
        app_id,
        str(e["version"]),
        str(e["url"]),
        str(e["sha256"]).lower(),
        int(e.get("size") or 0),
        str(e.get("notes") or ""),
    )


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "VulcanUpdates"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(rel: Release, dest: Path | None = None) -> Path:
    """Installer of `rel` in `dest` (default cache_dir()), sha256-verified; reused when present."""
    dest = dest or cache_dir()
    dest.mkdir(parents=True, exist_ok=True)
    base = re.split(r"[\\/]", rel.url)[-1]
    name = re.sub(r"[^\w.\-]", "_", base) or f"{rel.app_id}-{rel.version}.exe"
    out = dest / name
    if out.is_file() and _sha256(out) == rel.sha256:
        return out
    part = out.with_name(out.name + ".part")
    if _remote(rel.url):
        with _open(rel.url, 60) as r, part.open("wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
    else:
        part.write_bytes(_read(rel.url))
    if _sha256(part) != rel.sha256:
        part.unlink(missing_ok=True)
        raise ValueError(f"sha256 mismatch: {rel.url}")
    part.replace(out)
    for old in dest.glob("*.exe"):  # installers of older versions of any app are no longer needed
        if old != out and old.name.split("-Setup-")[0] == out.name.split("-Setup-")[0]:
            old.unlink(missing_ok=True)
    return out


def installer_command(installer: Path) -> list[str]:
    return [str(installer), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]


def launcher_command(installer: Path, pid: int) -> list[str]:
    """Hidden PowerShell that waits for process `pid` (the closing app) to end, then starts the
    installer: started earlier, Setup sees the app still running and a silent install gives up."""
    exe, *args = installer_command(installer)

    def q(s: str) -> str:
        return "'" + s.replace("'", "''") + "'"

    script = (
        f"Wait-Process -Id {int(pid)} -Timeout 120 -ErrorAction SilentlyContinue; "
        f"Start-Process -FilePath {q(exe)} -ArgumentList {','.join(q(a) for a in args)}"
    )
    return [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-WindowStyle",
        "Hidden",
        "-Command",
        script,
    ]


def installed_copy() -> bool:
    """True for a frozen exe installed by its Inno Setup installer (not portable zip/source)."""
    return (
        bool(getattr(sys, "frozen", False))
        and (Path(sys.executable).parent / "unins000.exe").is_file()
    )


def _ask(app_name: str, rel: Release, current: str) -> bool:
    import ctypes

    notes = f"\n\n{rel.notes.strip()[:600]}" if rel.notes.strip() else ""
    text = (
        f"{app_name} {rel.version} đã tải xong (bạn đang dùng {current}).{notes}\n\n"
        f"Cài bản mới khi bạn đóng phần mềm?\n"
        f"Install {app_name} {rel.version} when you close the app?"
    )
    mb_yesno, mb_iconinfo, mb_topmost, mb_setforeground, idyes = 0x4, 0x40, 0x40000, 0x10000, 6
    flags = mb_yesno | mb_iconinfo | mb_topmost | mb_setforeground
    title = f"{app_name} — Cập nhật / Update"
    return ctypes.windll.user32.MessageBoxW(None, text, title, flags) == idyes


def _worker(app_id: str, current: str, app_name: str) -> None:
    global _pending
    try:
        rel = check(app_id, current)
        if rel is None:
            return
        path = download(rel)
        if _ask(app_name, rel, current):
            with _lock:
                _pending = (path, rel.sha256)
    except Exception:  # offline, proxy, bad manifest...: never disturb the app
        return


def start(app_id: str, current: str, app_name: str) -> threading.Thread | None:
    """Background update check (installed frozen copies only). Returns the thread, or None."""
    if os.environ.get("VULCAN_NO_UPDATE") == "1" or not installed_copy():
        return None
    t = threading.Thread(
        target=_worker, args=(app_id, current, app_name), name="updater", daemon=True
    )
    t.start()
    return t


def finish() -> bool:
    """After the main window closed: start the accepted installer. True if it was started."""
    with _lock:
        pending = _pending
    if pending is None:
        return False
    path, sha256 = pending
    try:
        if _sha256(path) != sha256:  # replaced or damaged since it was downloaded
            return False
    except OSError:
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(launcher_command(path, os.getpid()), close_fds=True, creationflags=flags)
    return True
