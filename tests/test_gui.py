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
    except tkinter.TclError as exc:
        pytest.skip(f"Tk not usable here: {str(exc).splitlines()[0]}")
    root.destroy()


def new_app():
    """Build the main window, skipping when Tcl itself cannot start.

    Some hosted CI runners (seen: GitHub windows-latest, Python 3.13) intermittently
    fail to load Tcl's init.tcl. That is an environment problem, not an app bug.
    """
    import tkinter

    from diamante.gui.app import DiamanteApp

    try:
        return DiamanteApp()
    except tkinter.TclError as exc:
        if "init.tcl" in str(exc):
            pytest.skip("Tcl installation not usable on this runner (init.tcl)")
        raise


@pytest.mark.parametrize("theme", ["light", "dark", "high_contrast"])
def test_main_window_builds(tk_display, theme, config_dir):
    from diamante.core.settings import AppSettings, save_settings

    save_settings(AppSettings(theme=theme))
    app = new_app()
    try:
        app.update()
        assert app.current is None
    finally:
        app.destroy()


def test_health_tab_renders_results(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.health.checks import CheckResult, Status
    from diamante.modules.health.gui import HealthTab

    ProfileStore().add(admin_profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, HealthTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        results = {
            "health": CheckResult("health", Status.OK, "ok", details={"healthy": True}),
            "services": CheckResult(
                "services",
                Status.CRITICAL,
                "1 down",
                details={
                    "total": 2,
                    "services": [
                        {"server": "mta1.example.org", "service": "mta", "running": False, "t": 0},
                        {"server": "mta1.example.org", "service": "proxy", "running": True, "t": 0},
                    ],
                },
            ),
            "queue": CheckResult(
                "queue",
                Status.WARNING,
                "q",
                details={
                    "servers": [
                        {
                            "server": "mta1.example.org",
                            "queues": {"deferred": 150},
                            "error": None,
                            "total": 150,
                        }
                    ]
                },
            ),
            "quota": CheckResult("quota", Status.UNKNOWN, "login failed"),
        }
        tab._done(results, None)
        app.update()
        services_text = tab.sections["services"].text.get("1.0", "end")
        assert "mta @ mta1.example.org" in services_text
        assert "login failed" in tab.sections["quota"].text.get("1.0", "end")
        assert "150" in tab.sections["queue"].text.get("1.0", "end")
    finally:
        app.destroy()


def test_reports_tab_builds_and_finishes(tk_display, config_dir, admin_profile, tmp_path):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.audit_reports.gui import ReportsTab
    from diamante.modules.audit_reports.model import Report

    profile = admin_profile.model_copy(update={"enabled_modules": ["health", "audit_reports"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, ReportsTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        for name, rid in tab.names.items():
            tab.kind.set(name)
            tab._on_kind(name)
            assert tab.report_id == rid
        tab.kind.set(next(n for n, r in tab.names.items() if r == "inactive"))
        tab.days.configure(state="normal")
        tab.days.delete(0, "end")
        tab.days.insert(0, "0")
        tab._on_kind("")
        assert tab._params() is None
        tab._finish("done", (Report("quota", "report.quota.title", "p", "h"), [tmp_path]))
        assert str(tmp_path) in tab.status.cget("text")
        tab._finish("error", RuntimeError("authToken=abc boom"))
        assert "abc" not in tab.status.cget("text")
    finally:
        app.destroy()
