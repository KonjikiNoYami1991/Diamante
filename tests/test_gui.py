"""GUI smoke tests: import always; build the window only when a display is available."""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest

from diamante.gui import themes


def test_gui_modules_import():
    for name in ("app", "about", "profile_editor", "wizard", "themes", "util"):
        importlib.import_module(f"diamante.gui.{name}")


def test_high_contrast_theme_covers_builtin_keys():
    import customtkinter

    builtin = Path(customtkinter.__file__).parent / "assets" / "themes" / "blue.json"
    expected = json.loads(builtin.read_text(encoding="utf-8"))
    ours = json.loads((themes.THEME_DIR / "high_contrast.json").read_text(encoding="utf-8"))
    for widget, keys in expected.items():
        assert widget in ours, widget
        if isinstance(keys, dict) and widget != "CTkFont":
            assert set(keys) <= set(ours[widget]), widget


def test_assets_present():
    assets = Path(__file__).resolve().parent.parent / "diamante" / "assets"
    assert (assets / "diamante.ico").read_bytes()[:4] == b"\x00\x00\x01\x00"
    assert (assets / "diamante.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def tk_display():
    import tkinter

    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display")
    root.destroy()


@pytest.mark.parametrize("theme", ["light", "dark", "high_contrast"])
def test_main_window_builds(tk_display, theme, config_dir):
    from diamante.core.settings import AppSettings, save_settings
    from diamante.gui.app import DiamanteApp

    save_settings(AppSettings(theme=theme))
    app = DiamanteApp()
    try:
        app.update()
        assert app.current is None
    finally:
        app.destroy()
