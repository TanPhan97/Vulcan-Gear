"""Self-update: version compare, manifest check, verified download (local files, no network)."""

import hashlib
import json

import pytest

from vulcan_gear import updater


def _channel(tmp_path, version="9.9.9", payload=b"fake installer", sha=None):
    inst = tmp_path / "srv" / f"VulcanGear-Setup-{version}.exe"
    inst.parent.mkdir(exist_ok=True)
    inst.write_bytes(payload)
    entry = {
        "version": version,
        "url": str(inst),
        "notes": "Fixes",
        "sha256": sha or hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
    }
    man = tmp_path / "srv" / "latest.json"
    man.write_text(json.dumps({"apps": {"vulcan-gear": entry}}), encoding="utf-8")
    return man


@pytest.mark.parametrize(
    ("a", "b", "newer"),
    [
        ("0.2.0", "0.1.0", True),
        ("0.10.0", "0.9.9", True),
        ("1.0", "1.0.0", False),
        ("1.0.1", "1.0.0rc1", True),
        ("v2.0.0", "1.9.9", True),
        ("0.1.0", "0.1.0", False),
        ("0.0.9", "0.1.0", False),
    ],
)
def test_is_newer(a, b, newer):
    assert updater.is_newer(a, b) is newer


def test_check_reports_only_newer_versions(tmp_path):
    man = _channel(tmp_path, "0.2.0")
    rel = updater.check("vulcan-gear", "0.1.0", str(man))
    assert rel is not None and rel.version == "0.2.0" and rel.notes == "Fixes"
    assert updater.check("vulcan-gear", "0.2.0", str(man)) is None
    assert updater.check("other-app", "0.1.0", str(man)) is None


def test_download_verifies_sha256_and_reuses_cache(tmp_path):
    rel = updater.check("vulcan-gear", "0.1.0", str(_channel(tmp_path)))
    out = updater.download(rel, tmp_path / "cache")
    assert out.read_bytes() == b"fake installer"
    mtime = out.stat().st_mtime_ns
    assert updater.download(rel, tmp_path / "cache") == out and out.stat().st_mtime_ns == mtime


def test_download_rejects_tampered_installer(tmp_path):
    man = _channel(tmp_path, sha="0" * 64)
    rel = updater.check("vulcan-gear", "0.1.0", str(man))
    with pytest.raises(ValueError, match="sha256"):
        updater.download(rel, tmp_path / "cache")
    assert not list((tmp_path / "cache").iterdir())


def test_download_drops_older_installers_of_same_app(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "VulcanGear-Setup-0.1.5.exe").write_bytes(b"old")
    (cache / "VulcanOther-Setup-0.3.0.exe").write_bytes(b"other app")
    out = updater.download(updater.check("vulcan-gear", "0.1.0", str(_channel(tmp_path))), cache)
    assert {p.name for p in cache.iterdir()} == {"VulcanOther-Setup-0.3.0.exe", out.name}


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://github.com/TanPhan97/vulcan-releases/releases/download/x/A-Setup-1.exe", True),
        ("https://raw.githubusercontent.com/TanPhan97/vulcan-releases/main/latest.json", True),
        ("http://github.com/TanPhan97/vulcan-releases/x.exe", False),
        ("https://github.com.evil.example/x.exe", False),
        ("https://evilgithub.com/x.exe", False),
        ("https://github.com@evil.example/x.exe", False),
        ("ftp://github.com/x.exe", False),
        (r"\\server\share\x.exe", False),
    ],
)
def test_only_https_from_github_is_trusted(url, ok):
    assert updater._trusted(url) is ok
    if not ok and "://" in url:  # refused before any connection is made
        with pytest.raises(ValueError, match="release channel"):
            updater._read(url)


def test_manifest_from_the_network_cannot_name_a_local_installer(tmp_path, monkeypatch):
    man = _channel(tmp_path)  # its entry points at a file on this disk
    monkeypatch.setattr(updater, "_read", lambda url: man.read_bytes())
    with pytest.raises(ValueError, match="release channel"):
        updater.check("vulcan-gear", "0.1.0", updater.MANIFEST_URL)


def test_redirect_outside_github_is_refused(monkeypatch):
    class Reply:
        closed = False

        def geturl(self):
            return "https://evil.example/x.exe"

        def close(self):
            self.closed = True

    reply = Reply()
    monkeypatch.setattr(updater.urllib.request, "urlopen", lambda *a, **k: reply)
    with pytest.raises(ValueError, match="redirected"):
        updater._open(updater.MANIFEST_URL, 1)
    assert reply.closed


def test_installer_changed_after_download_is_not_started(tmp_path, monkeypatch):
    rel = updater.check("vulcan-gear", "0.1.0", str(_channel(tmp_path)))
    out = updater.download(rel, tmp_path / "cache")
    started = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *a, **k: started.append(a))
    monkeypatch.setattr(updater, "_pending", (out, rel.sha256))
    assert updater.finish() is True and len(started) == 1
    out.write_bytes(b"something else")
    assert updater.finish() is False and len(started) == 1
    out.unlink()
    assert updater.finish() is False and len(started) == 1


def test_not_started_outside_installed_exe(monkeypatch):
    monkeypatch.delenv("VULCAN_NO_UPDATE", raising=False)
    assert updater.start("vulcan-gear", "0.1.0", "Vulcan Gear") is None  # source run
    assert updater.finish() is False


def test_installer_runs_silently(tmp_path):
    cmd = updater.installer_command(tmp_path / "x.exe")
    assert cmd[0].endswith("x.exe") and "/SILENT" in cmd and "/CLOSEAPPLICATIONS" in cmd


def test_launcher_waits_for_app_then_starts_installer(tmp_path):
    cmd = updater.launcher_command(tmp_path / "it's Setup.exe", 4242)
    script = cmd[-1]
    assert cmd[0] == "powershell.exe" and "Hidden" in cmd
    assert script.index("Wait-Process -Id 4242") < script.index("Start-Process")
    assert "it''s Setup.exe'" in script and "'/SILENT'" in script
