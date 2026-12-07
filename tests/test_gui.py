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

    Some hosted CI runners (seen: GitHub windows-latest, Python 3.12 and 3.13)
    intermittently fail to load Tcl/Tk's own library files (init.tcl, tk.tcl, ttk/*.tcl);
    a partly loaded init.tcl shows up as a missing ``tcl_findLibrary`` command.
    That is an environment problem, not an app bug.
    """
    import tkinter

    from diamante.gui.app import DiamanteApp

    try:
        return DiamanteApp()
    except tkinter.TclError as exc:
        message = str(exc)
        if any(m in message for m in TCL_INSTALL_ERRORS):
            pytest.skip(f"Tcl/Tk installation not usable on this runner: {message[:80]}")
        raise


def close_app(app) -> None:
    """Let pending Tk ``after`` callbacks (dialog icons, grabs...) run while the windows
    still exist, then destroy: a callback left pending can crash the next Tk interpreter."""
    import time

    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        app.update()
        time.sleep(0.02)
    app.destroy()


TCL_INSTALL_ERRORS = (
    "usable init.tcl",
    "usable tk.tcl",
    "tk wasn't installed properly",
    'invalid command name "tcl_findLibrary"',  # init.tcl loaded only in part
)


@pytest.mark.parametrize("theme", ["light", "dark", "high_contrast"])
def test_main_window_builds(tk_display, theme, config_dir):
    from diamante.core.settings import AppSettings, save_settings

    save_settings(AppSettings(theme=theme))
    app = new_app()
    try:
        app.update()
        assert app.current is None
    finally:
        close_app(app)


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
        close_app(app)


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
        close_app(app)


def test_queue_tab_and_confirm_dialog(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.core.writes import PlannedChange
    from diamante.gui.confirm import ConfirmDialog
    from diamante.modules.queue.api import QueueItem, QueuePage, SummaryItem
    from diamante.modules.queue.gui import QueueTab

    profile = admin_profile.model_copy(update={"enabled_modules": ["queue"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, QueueTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        assert tab.dry_run.get() is True  # read-only profile: dry run forced
        item = QueueItem(
            "4F2A1B3C9D",
            None,
            "a@example.org",
            "b@example.net",
            "example.org",
            "example.net",
            10,
            "h",
            "192.0.2.1",
            "timeout",
            "",
            "",
        )
        page = QueuePage(
            "mta1.example.org",
            "deferred",
            None,
            False,
            120,
            True,
            0,
            {"reason": [SummaryItem("timeout", 1)]},
            [item],
        )
        tab._loaded((["mta1.example.org"], page), None)
        assert tab.tree.get_children() == ("4F2A1B3C9D",)
        assert str(tab.next_btn.cget("state")) == "normal"
        assert str(tab.prev_btn.cget("state")) == "disabled"
        tab._action("hold")  # nothing selected
        assert tab.state_label.cget("text")
        tab._loaded(None, RuntimeError("authToken=abc down"))
        assert "abc" not in tab.state_label.cget("text")

        dialog = ConfirmDialog(
            app, PlannedChange("queue.hold", "t", "hold 1", ("x",)), dry_run=False
        )
        assert str(dialog.ok_btn.cget("state")) == "disabled"
        dialog._ok()
        assert dialog.result is False
        dialog.checked.set(True)
        dialog._toggle()
        dialog._ok()
        assert dialog.result is True
    finally:
        close_app(app)


def test_accounts_tab_and_dialogs(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.accounts import api, plans
    from diamante.modules.accounts.gui import (
        AccountsTab,
        NewAccountDialog,
        OffboardingDialog,
        PasswordDialog,
    )

    profile = admin_profile.model_copy(update={"enabled_modules": ["accounts"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, AccountsTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        assert tab.dry_run.get() is True
        account = api.Account("u@example.org", "id1", {"zimbraAccountStatus": ["active"]})
        tab._loaded((account, [api.Membership("l@example.org", "d1", "", False)], []), None)
        assert "l@example.org" in tab.info.get("1.0", "end")
        tab._confirm_and_run(plans.Plan("nothing", "u@example.org", notes=["n"]), None)
        assert "nothing" in tab.results.get("1.0", "end")
        tab._loaded(None, RuntimeError("password=abc boom"))
        assert "abc" not in tab.status.cget("text")

        off = OffboardingDialog(tab, "u@example.org")
        off.forward.insert(0, "boss@example.org")
        off._ok()
        assert off.options.forward_to == "boss@example.org" and off.options.status == "locked"
        new = NewAccountDialog(tab)
        new.entries["name"].insert(0, "not-an-address")
        new._ok()
        assert new.values is None and new.error.cget("text")
        new.entries["name"].delete(0, "end")
        new.entries["name"].insert(0, "new@example.org")
        new._ok()
        assert new.values == ("new@example.org", {}, None)
        PasswordDialog(tab, "Secret-1").destroy()
    finally:
        close_app(app)


def test_signatures_tab_builds(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.signatures import plans
    from diamante.modules.signatures.gui import SignaturesTab
    from diamante.modules.signatures.template import Template, render

    profile = admin_profile.model_copy(update={"enabled_modules": ["signatures"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, SignaturesTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        # Read-only profile: preview only.
        assert tab.check_btn.cget("state") == "disabled"
        assert tab.apply_btn.cget("state") == "disabled"
        tab.boxes["text"].insert("1.0", "{{unknown}}")
        assert tab._template() is None and tab.status.cget("text")
        tab.boxes["text"].delete("1.0", "end")
        tab.boxes["text"].insert("1.0", "{{displayName}}")
        template = tab._template()
        assert template is not None and template.text == "{{displayName}}"
        tab.preview()  # no accounts or domain: nothing starts
        assert tab.status.cget("text") and not tab._busy
        tab.template = Template(name="x", text="{{name}}")
        tab.targets = [plans.Target("u@example.org", render(tab.template, "u@example.org", {}))]
        tab._update_buttons()
        assert tab.save_btn.cget("state") == "normal"
        assert tab.check_btn.cget("state") == "disabled"
    finally:
        close_app(app)


def test_mailbox_tab_builds(tk_display, config_dir, admin_profile, user_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.mailbox import api
    from diamante.modules.mailbox.gui import MailboxTab

    profile = admin_profile.model_copy(update={"enabled_modules": ["mailbox"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, MailboxTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        assert tab.delegated and tab.search_btn.cget("state") == "disabled"
        tab.open()  # read-only admin profile: refused before any dialog or request
        assert "write" in tab.status.cget("text").lower() or tab.status.cget("text")
        assert tab._session is None
        tab._session = object()  # pretend a mailbox is open
        tab._loaded(([api.MessageSummary("257", subject="Hello", flags="a")], True), None)
        assert tab.tree.get_children() == ("257",)
        assert tab.next_btn.cget("state") == "normal"
        tab._loaded(None, RuntimeError("password=abc boom"))
        assert "abc" not in tab.status.cget("text")
    finally:
        close_app(app)


def test_watcher_tab_builds(tk_display, config_dir, user_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.watcher.gui import WatcherTab

    profile = user_profile.model_copy(update={"enabled_modules": ["watcher"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, WatcherTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        assert not tab.delegated and tab.account.get() == profile.username
        assert tab.stop_btn.cget("state") == "disabled"
        spec = tab.spec()
        assert spec is not None and spec.rules == ("log",) and spec.account is None
        for var in tab.rule_vars.values():
            var.set(False)
        assert tab.spec() is None and tab.status.cget("text")
        tab.events.put("line from the worker")
        tab._drain()
        assert "line from the worker" in tab.log.get("1.0", "end")
    finally:
        close_app(app)


def test_compare_tab_renders_and_filters(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.compare.diff import Entity, compare
    from diamante.modules.compare.gui import CompareTab

    profile = admin_profile.model_copy(update={"enabled_modules": ["compare"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, CompareTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        tab.run()  # no objects yet
        assert tab.status.cget("text") and not tab._busy
        tab.slot_names[0].insert(0, "a@example.org")
        tab.slot_names[1].insert(0, "b@example.org")
        assert [t.name for t in tab.targets()] == ["a@example.org", "b@example.org"]
        a = Entity("account", "a@example.org", "p", {"attrs": {"q": ["1"], "z": ["x"]}})
        b = Entity("account", "b@example.org", "p", {"attrs": {"q": ["2"], "z": ["x"]}})
        tab._done(compare([a, b]), None)
        section = tab.tree.get_children()[0]
        rows = tab.tree.get_children(section)
        assert [tab.tree.item(r, "text") for r in rows] == ["q"]  # differences only
        assert "≠" in tab.tree.item(rows[0], "values")[-1]  # status in text, not colour only
        tab.only_diff.set(False)
        tab.filter.insert(0, "z")
        tab.render()
        rows = tab.tree.get_children(tab.tree.get_children()[0])
        assert [tab.tree.item(r, "text") for r in rows] == ["z"]
        assert tab.export_btn.cget("state") == "normal"
    finally:
        close_app(app)


def test_calendar_tab_shows_grid_and_free_slots(tk_display, config_dir, user_profile):
    from datetime import date, datetime, time

    from diamante.core.profiles import ProfileStore
    from diamante.modules.calendar.api import Slot
    from diamante.modules.calendar.gui import CalendarTab, people_from

    assert people_from("a@example.org; b@example.org\nA@example.org") == [
        "a@example.org",
        "b@example.org",
    ]
    profile = user_profile.model_copy(update={"enabled_modules": ["calendar"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, CalendarTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        tab.run()  # nobody entered
        assert tab.status.cget("text") and not tab._busy
        tab.first.delete(0, "end")
        tab.first.insert(0, "2026-12-07")
        tab.days.delete(0, "end")
        tab.days.insert(0, "1")
        window = tab.window()
        day = date(2026, 12, 7)
        busy = Slot(
            datetime.combine(day, time(9)).astimezone(),
            datetime.combine(day, time(17)).astimezone(),
            "busy",
        )
        tab.show({"a@example.org": [busy]}, window, 30)
        text = tab.output.get("1.0", "end")
        assert "a@example.org" in text and "█" in text and "17:00 - 18:00" in text
        tab.day_start.delete(0, "end")
        tab.day_start.insert(0, "nine")
        with pytest.raises(ValueError):
            tab.window()
    finally:
        close_app(app)


def test_whohas_tab_renders_and_filters(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.whohas.api import AccessEntry
    from diamante.modules.whohas.gui import WhoHasTab

    profile = admin_profile.model_copy(update={"enabled_modules": ["whohas"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, WhoHasTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        tab.run()  # nothing entered
        assert tab.status.cget("text") and not tab._busy
        assert tab.folder.cget("state") == "disabled"
        entries = [
            AccessEntry("bob@example.org", "usr", "grant", "a@example.org", "sendAs"),
            AccessEntry("all", "all", "grant", "a@example.org", "sendToDistList", deny=True),
            AccessEntry("carol@example.org", "usr", "share", "/Calendar", "r", via="staff"),
        ]
        tab._done(entries, None)
        groups = tab.tree.get_children()
        assert len(groups) == 2
        rows = [tab.tree.item(r, "values") for r in tab.tree.get_children(groups[0])]
        assert any(str(v[2]).startswith("DENY") for v in rows)  # deny in words
        tab.filter.insert(0, "carol")
        tab.render()
        assert len(tab.tree.get_children()) == 1
    finally:
        close_app(app)


def test_doctor_tab_renders_explains_and_saves_selectors(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.doctor.gui import DoctorTab
    from diamante.modules.doctor.model import DoctorReport, Finding, Severity

    profile = admin_profile.model_copy(update={"enabled_modules": ["doctor"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, DoctorTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        for var in tab.section_vars.values():
            var.set(False)
        tab.run()  # no section chosen
        assert tab.status.cget("text") and not tab._busy
        report = DoctorReport(
            findings=[
                Finding("dns_mx", Severity.CRITICAL, "example.org", "doc.f.mx_missing"),
                Finding(
                    "dns_spf", Severity.OK, "example.org", "doc.f.spf_ok", {"record": "v=spf1 -all"}
                ),
            ],
            sections=("dns",),
        )
        tab._done(report, None)
        groups = tab.tree.get_children()
        assert len(groups) == 2
        first = tab.tree.get_children(groups[0])[0]
        assert tab.tree.item(first, "text") == Severity.CRITICAL.label  # severity in words
        tab.tree.selection_set(first)
        tab._explain()
        assert "MX" in tab.why.get("1.0", "end")
        tab.problems_only.set(True)
        tab.render()
        assert len(tab.tree.get_children()) == 1
        tab.selectors.delete(0, "end")
        tab.selectors.insert(0, "sel1, example.org:s2")
        tab.save_selectors()
        assert ProfileStore().get(profile.name).dkim_selectors == ["sel1", "example.org:s2"]
        tab.selectors.insert(0, "bad sel,")
        tab.save_selectors()  # invalid: refused with a message, profile unchanged
        assert ProfileStore().get(profile.name).dkim_selectors == ["sel1", "example.org:s2"]
    finally:
        close_app(app)


def test_finder_tab_modes_render(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.finder import api
    from diamante.modules.finder.gui import FinderTab

    profile = admin_profile.model_copy(update={"enabled_modules": ["finder"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, FinderTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        tab.run()  # nothing entered
        assert tab.status.cget("text") and not tab._busy
        found = [
            api.DirEntry("account", "alice@example.org", "1", "Alice", "active"),
            api.DirEntry("alias", "boss@example.org", "2", target="alice@example.org"),
        ]
        tab._done(("text", found), None)
        assert len(tab.tree.get_children()) == 2
        owners = api.Owners(
            "x@example.org",
            [found[0], api.DirEntry("dl", "staff@example.org", "3")],
            [],
        )
        tab._done(("owner", owners), None)
        assert "CONFL" in tab.status.cget("text")  # the problem in words
        root = api.Node(
            "staff@example.org",
            "list",
            [api.Node("alice@example.org", "member"), api.Node("staff@example.org", "cycle")],
        )
        tree = api.ListTree(root, ["alice@example.org"], ["staff → staff"], 1, False)
        tab._done(("tree", tree), None)
        assert len(tab.tree.get_children()) == 3  # hierarchy, recipients, cycles
        tab.filter.insert(0, "alice")
        tab.render()
        assert len(tab.tree.get_children()) == 1  # filtered: recipients only
        tab._done(("conflicts", []), None)
        assert tab.tree.get_children() == ()
    finally:
        close_app(app)


def test_compare_tab_saves_snapshots(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.compare import snapshots
    from diamante.modules.compare.diff import Entity, compare
    from diamante.modules.compare.gui import CompareTab

    profile = admin_profile.model_copy(update={"enabled_modules": ["compare"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tab = next(
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, CompareTab)
        )
        tab.since_snapshot()  # no object, no snapshot
        assert tab.status.cget("text") and not tab._busy
        a = Entity("cos", "a", profile.name, {"attrs": {"q": ["1"]}})
        b = Entity("cos", "b", profile.name, {"attrs": {"q": ["2"]}})
        tab._done(compare([a, b]), None)
        assert tab.save_btn.cget("state") == "normal"
        tab.save_snapshots()
        assert len(snapshots.list_snapshots(profile, "cos")) == 2
    finally:
        close_app(app)


def test_dialog_closed_immediately_does_not_crash(tk_display, config_dir):
    from diamante.gui.dialog import Dialog

    app = new_app()
    try:
        dialog = Dialog(app)
        dialog.geometry("300x200")
        dialog.transient(app)
        dialog.destroy()  # hidden now, destroyed once its own callbacks have run
        assert dialog.winfo_exists() and not dialog.winfo_viewable()
    finally:
        close_app(app)


def test_profile_form_keeps_doctor_settings(tk_display, config_dir, admin_profile):
    import customtkinter as ctk

    from diamante.gui.profile_editor import ProfileForm

    profile = admin_profile.model_copy(
        update={
            "thresholds": admin_profile.thresholds.model_copy(
                update={"cert_warn_days": 45, "admin_inactive_days": 120}
            ),
            "dkim_selectors": ["sel1", "example.org:s2"],
        }
    )
    root = ctk.CTk()
    try:
        form = ProfileForm(root, profile)
        built = form.build_profile()
        assert built.thresholds.cert_warn_days == 45
        assert built.thresholds.admin_inactive_days == 120
        assert built.dkim_selectors == ["sel1", "example.org:s2"]
        form.dkim.delete(0, "end")
        form.dkim.insert(0, "bad sel")
        with pytest.raises(ValueError):
            form.build_profile()
    finally:
        root.destroy()


def test_nice_ticks_cover_range():
    from diamante.gui.charts import nice_ticks

    ticks = nice_ticks(0, 87)
    assert ticks[0] <= 0 and ticks[-1] >= 87 and len(ticks) <= 8
    assert nice_ticks(5, 5)[-1] >= 5  # flat data still gets an axis


def test_history_tab_views_and_chart(tk_display, config_dir, admin_profile):
    from datetime import UTC, datetime, timedelta

    from diamante.core.profiles import ProfileStore
    from diamante.modules.history.gui import HistoryTab
    from diamante.modules.history.store import HistoryStore

    profile = admin_profile.model_copy(update={"enabled_modules": ["history"]})
    ProfileStore().add(profile)
    store = HistoryStore(profile)
    now = datetime.now(UTC)
    for d in range(5):
        at = now - timedelta(days=4 - d)
        store.add(
            [
                ("queue", "mta.example.org", 10 + d),
                ("services_down", "", 0),
                ("services_total", "", 20),
                ("quota_used", "alice@example.org", (1 + d) * 1024**3),
                ("quota_limit", "alice@example.org", 10 * 1024**3),
            ],
            at=at,
        )
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, HistoryTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        app.update()
        rows = [tab.table.item(i, "values") for i in tab.table.get_children()]
        assert rows[0][0] == "mta.example.org" and rows[0][1] == "14"
        assert "mta.example.org" in tab.chart.legend.cget("text")
        assert tab.chart.canvas.find_all()  # something drawn
        tab.view.set(next(k for k, v in tab.view_names.items() if v == "quota"))
        tab.render()
        row = tab.table.item(tab.table.get_children()[0], "values")
        assert row[0] == "alice@example.org" and row[5] == "5"  # 5 GB of 10, +1 GB/day
        tab.view.set(next(k for k, v in tab.view_names.items() if v == "services"))
        tab.render()
        assert len(tab.table.get_children()) == 2
        user_tab_profile = profile.model_copy(update={"use_admin": False})
        tab.profile = user_tab_profile
        tab.record_now()  # refused: needs an admin profile
        assert not tab._busy
    finally:
        close_app(app)


def test_bulk_tab_picks_and_plans(tk_display, config_dir, admin_profile):
    from diamante.core.profiles import ProfileStore
    from diamante.core.writes import PlannedChange
    from diamante.modules.accounts.plans import Plan, Step
    from diamante.modules.bulk.align import ALL, Pick, Snapshot
    from diamante.modules.bulk.gui import SEP, BulkTab, combined_change

    profile = admin_profile.model_copy(update={"enabled_modules": ["bulk"]})
    ProfileStore().add(profile)
    app = new_app()
    try:
        app.update()
        tabs = [
            w
            for w in app.tabs.winfo_children()
            for w in w.winfo_children()
            if isinstance(w, BulkTab)
        ]
        assert len(tabs) == 1
        tab = tabs[0]
        tab.read_align()  # nothing entered
        assert tab.align_status.cget("text") and not tab.busy
        tab.plan_align()
        assert tab.align_status.cget("text")

        def snap(name, attrs, aliases):
            return Snapshot(
                "account",
                name,
                profile,
                "id-" + name,
                {"attrs": attrs, "aliases": {a: [] for a in aliases}, "memberships": {}},
            )

        tab.source = snap(
            "a@example.org", {"zimbraZimletAvailableZimlets": ["z1", "z2"]}, ["x@example.org"]
        )
        tab.receivers = [snap("b@example.org", {"zimbraZimletAvailableZimlets": ["z1"]}, [])]
        tab.render_align()
        sections = tab.tree.get_children()
        assert [s.split(SEP)[0] for s in sections] == ["attrs", "aliases"]
        attr_row = tab.tree.get_children(sections[0])[0]
        values = tab.tree.get_children(attr_row)
        assert len(values) == 2  # one child per value: granular choice
        tab.tree.selection_set([values[1], sections[1]])
        assert set(tab.selected_picks()) == {
            Pick("attrs", "zimbraZimletAvailableZimlets", "z2"),
            Pick("aliases", ALL),
        }
        plan = Plan("Align b", "b@example.org")
        plan.steps.append(
            Step(
                PlannedChange("x", "b@example.org", "set 1 attribute(s)", ("a: 1 -> 2",)), run=print
            )
        )
        empty = Plan("Align c", "c@example.org")
        tab.align_panel.show([(profile, plan), (profile, empty)], ["d@example.org: not found"])
        assert tab.align_panel.apply_btn.cget("state") == "normal"
        text = tab.align_panel.box.get("1.0", "end")
        assert "a: 1 -> 2" in text and "not found" in text
        change = combined_change(tab.align_panel.pending)
        assert change.target == "b@example.org" and "a: 1 -> 2" in "\n".join(change.lines)
    finally:
        close_app(app)
