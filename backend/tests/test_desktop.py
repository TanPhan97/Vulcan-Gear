"""Desktop shell helpers that do not need a window (theme persistence, startup background)."""

import json

from vulcan_gear import desktop


def test_theme_defaults_to_dark_when_missing_or_broken(tmp_path):
    f = tmp_path / "ui_settings.json"
    assert desktop.load_theme(f) == "dark"
    f.write_text("{not json", encoding="utf-8")
    assert desktop.load_theme(f) == "dark"
    f.write_text("[1, 2]", encoding="utf-8")
    assert desktop.load_theme(f) == "dark"


def test_save_theme_round_trip_keeps_other_keys(tmp_path):
    f = tmp_path / "sub" / "ui_settings.json"
    assert desktop.save_theme("light", f)
    assert desktop.load_theme(f) == "light"
    f.write_text(json.dumps({"theme": "light", "other": 3}), encoding="utf-8")
    assert desktop.save_theme("dark", f)
    assert json.loads(f.read_text(encoding="utf-8")) == {"theme": "dark", "other": 3}
    assert not desktop.save_theme("blue", f)
    assert desktop.load_theme(f) == "dark"


def test_window_background_matches_theme_tokens():
    assert desktop.window_background("dark") == "#1d2025"
    assert desktop.window_background("light") == "#eef0f3"
    assert desktop.window_background("??") == "#1d2025"
