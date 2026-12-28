"""Qt interface: themes (WCAG AA), worker, confirmation, profile form, main window,
command palette, recents and favourites. Runs headless (Qt "offscreen" platform)."""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtWidgets import QApplication, QWidget

from diamante.core.i18n import t
from diamante.core.profiles import ProfileStore, TlsMode
from diamante.core.recents import MAX_RECENT, Recents
from diamante.core.writes import PlannedChange
from diamante.qt import theme
from diamante.qt.confirm import ConfirmDialog
from diamante.qt.palette import Command, CommandPalette, matches
from diamante.qt.profile_editor import ProfileForm
from diamante.qt.worker import run_in_background


@pytest.fixture(scope="session")
def qapp():
    from diamante.qt.app import create_app

    return create_app([])


def wait_until(app, condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("timed out")
        app.processEvents()
        time.sleep(0.01)


# --------------------------------------------------------------------------- theme
@pytest.mark.parametrize("name", sorted(theme.PALETTES))
def test_palettes_meet_wcag_aa(name):
    palette = theme.PALETTES[name]
    for fg, bg in theme.TEXT_PAIRS:
        ratio = theme.contrast(getattr(palette, fg), getattr(palette, bg))
        assert ratio >= theme.WCAG_AA, f"{name}: {fg} on {bg} = {ratio:.2f}"


@pytest.mark.parametrize("name", sorted(theme.PALETTES))
def test_controls_and_focus_meet_wcag_non_text_contrast(name):
    palette = theme.PALETTES[name]
    for fg, bg in theme.UI_PAIRS:
        ratio = theme.contrast(getattr(palette, fg), getattr(palette, bg))
        assert ratio >= theme.WCAG_UI, f"{name}: {fg} on {bg} = {ratio:.2f}"


def test_contrast_and_resolve(qapp):
    assert theme.contrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert theme.contrast("#777777", "#777777") == pytest.approx(1.0)
    for name in theme.PALETTES:
        assert theme.resolve(name) in (name, "high_contrast")
    assert theme.resolve(theme.SYSTEM) in theme.PALETTES
    assert theme.apply(qapp, "light") in ("light", "high_contrast")
    assert "QPushButton:focus" in qapp.styleSheet()  # visible keyboard focus
    theme.apply(qapp, "dark")


# --------------------------------------------------------------------------- worker
def test_worker_delivers_on_gui_thread(qapp):
    import threading

    owner = QWidget()
    got = []
    run_in_background(
        owner, lambda: 41 + 1, lambda r, e: got.append((r, e, threading.current_thread()))
    )
    run_in_background(owner, lambda: 1 / 0, lambda r, e: got.append((r, type(e), None)))
    wait_until(qapp, lambda: len(got) == 2)
    assert (42, None, threading.main_thread()) in got
    assert (None, ZeroDivisionError, None) in got
    gone = QWidget()
    late = []
    run_in_background(gone, lambda: time.sleep(0.05), lambda r, e: late.append(r))
    import shiboken6

    shiboken6.delete(gone)
    time.sleep(0.2)
    for _ in range(20):
        qapp.processEvents()
    assert late == []  # owner destroyed: no callback


# --------------------------------------------------------------------------- confirm
def test_confirm_dialog_needs_the_checkbox(qapp):
    change = PlannedChange("x", "a@example.org", "summary", ("line 1", "line 2"))
    dialog = ConfirmDialog(None, change, dry_run=False)
    assert "line 2" in dialog.text.toPlainText()
    assert not dialog.ok_btn.isEnabled() and not dialog.ok_btn.isDefault()
    dialog._ok()
    assert dialog.result() == 0  # not accepted without the box
    dialog.checked.setChecked(True)
    assert dialog.ok_btn.isEnabled()
    dialog._ok()
    assert dialog.result() == 1
    dry = ConfirmDialog(None, change, dry_run=True)
    assert dry.ok_btn.text() != dialog.ok_btn.text()


# --------------------------------------------------------------------------- profile form
def test_profile_form_round_trip(qapp, admin_profile):
    form = ProfileForm(None, admin_profile)
    form.write_mode.setChecked(True)
    form.days["cert_warn_days"].setText("20")
    form.dkim.setText("s1, s2")
    built = form.build_profile()
    assert built.id == admin_profile.id and built.write_mode_enabled
    assert built.thresholds.cert_warn_days == 20 and built.dkim_selectors == ["s1", "s2"]
    form.timeout.setText("abc")
    with pytest.raises(ValueError):
        form.build_profile()
    new = ProfileForm(None, None)
    assert new.user_port.text() == "443" and new.admin_port.text()
    new.tls_mode.setCurrentIndex(new.tls_mode.findData(TlsMode.INSECURE.value))
    assert not new.tls_warning.isHidden()
    new.name.setText("x")
    with pytest.raises(ValueError):
        new.build_profile()  # host and user missing
    assert all(w.accessibleName() for w in (new.name, new.host, new.password, new.tls_mode))


def test_profile_dialog_save_password_box(qapp, admin_profile):
    from diamante.core import secrets
    from diamante.qt.profile_editor import ProfileDialog

    store = ProfileStore()
    profile = store.add(admin_profile)
    secrets.set_password(profile.id, "saved")
    secrets.forget_session()
    try:
        dialog = ProfileDialog(None, store, profile=profile)
        assert dialog.form.save_password.isChecked()
        # unticked: out of the keyring, kept for this session
        dialog.form.save_password.setChecked(False)
        dialog._save()
        assert not secrets.is_saved(profile.id)
        assert secrets.session_password(profile.id) == "saved"
        dialog = ProfileDialog(None, store, profile=profile)
        assert not dialog.form.save_password.isChecked()
        assert dialog.form.password.placeholderText() == t("form.password_session_hint")
        # typed while not saved: replaces the session one, still not saved
        dialog.form.password.setText("typed")
        dialog._save()
        assert secrets.session_password(profile.id) == "typed" and not secrets.is_saved(profile.id)
        # ticked again with nothing typed: the session password goes to the keyring
        dialog = ProfileDialog(None, store, profile=profile)
        dialog.form.save_password.setChecked(True)
        dialog._save()
        assert secrets.get_password(profile.id) == "typed"
        assert secrets.session_password(profile.id) is None
        # a new profile that saves needs a password; one that does not, can wait
        new = ProfileDialog(None, store)
        assert new.form.save_password.isChecked()
        new.form.name.setText("lab-new")
        new.form.host.setText("mail.example.org")
        new.form.username.setText("new@example.org")
        new._save()
        assert new.result_label.text().endswith(t("form.password_required"))
        assert not store.exists("lab-new")
        new.form.save_password.setChecked(False)
        new._save()
        added = next(p for p in store.all() if p.name == "lab-new")
        assert not secrets.has_password(added.id)
    finally:
        secrets.forget_session()


# --------------------------------------------------------------------------- recents
def test_recents(config_dir, admin_profile):
    r = Recents(admin_profile.id)
    for i in range(MAX_RECENT + 3):
        r.add_recent("account", f"u{i}@example.org")
    r.add_recent("account", "U0@example.org")
    assert len(r.recent()) == MAX_RECENT and r.recent()[0].name == "U0@example.org"
    assert r.toggle_favourite("page", "doctor") and r.is_favourite("page", "doctor")
    again = Recents(admin_profile.id)  # persisted
    assert again.favourites()[0].name == "doctor" and len(again.recent()) == MAX_RECENT
    assert not again.toggle_favourite("page", "doctor")
    with pytest.raises(ValueError):
        r.add_recent("Bad Kind", "x")
    with pytest.raises(ValueError):
        Recents("../etc")
    r.path.write_text("{broken", encoding="utf-8")
    assert Recents(admin_profile.id).recent() == []
    text = again.path.read_text(encoding="utf-8")
    assert "password" not in text.lower()


def test_recents_remove_one(config_dir, admin_profile):
    r = Recents(admin_profile.id)
    r.add_recent("account", "a@example.org")
    r.add_recent("mailbox", "a@example.org")
    assert r.remove_recent("account", "A@example.org ")  # same object, any case
    assert [(i.kind, i.name) for i in r.recent()] == [("mailbox", "a@example.org")]
    assert not r.remove_recent("account", "a@example.org")  # already gone
    assert [i.kind for i in Recents(admin_profile.id).recent()] == ["mailbox"]  # persisted


# --------------------------------------------------------------------------- palette
def test_palette_filter(qapp):
    ran = []
    cmds = [
        Command("Doctor", lambda: ran.append("doc"), "Open", "doctor"),
        Command("lab-admin", lambda: ran.append("prof"), "Profile", "mail.example.org"),
    ]
    assert matches(cmds[0], "op doc") and not matches(cmds[0], "profile")
    assert matches(cmds[1], "example")
    dialog = CommandPalette(None, cmds)
    dialog.query.setText("lab")
    assert dialog.visible_texts() == ["Profile: lab-admin"]
    dialog._run_item(dialog.list.item(0))
    assert dialog.chosen is cmds[1]


# --------------------------------------------------------------------------- main window
def test_main_window(qapp, config_dir, admin_profile):
    from diamante.qt.app import HOME, PAGE, MainWindow

    profile = admin_profile.model_copy(
        update={"enabled_modules": ["health", "doctor"], "tls_mode": TlsMode.INSECURE}
    )
    store = ProfileStore()
    store.add(profile)
    window = MainWindow(open_wizard=False)
    try:
        assert window.page_ids() == [HOME, "health", "doctor"]
        badges = window.badge_texts()
        assert any("✖" in b for b in badges) and any("✔" in b for b in badges)
        assert window.show_page("doctor") and window.current_page() == "doctor"
        texts = [c.text for c in window.commands()]
        assert any("lab-admin" in x for x in texts)
        window.toggle_favourite(PAGE, "doctor")
        assert window.page_ids() == [HOME, "doctor", "health"]  # favourites first
        assert window.page_group("doctor") == "favourites"
        assert window.page_group("health") == "monitoring"
        assert window.current_page() == "doctor"
        opened = []
        window.register_opener("account", "health", opened.append)
        window.remember("account", "alice@example.org")
        assert window.recent_list.item(0).text().endswith("alice@example.org")
        window._open_item(window.recent_list.item(0))
        assert opened == ["alice@example.org"] and window.current_page() == "health"
        assert not window.open_object("mailbox", "x@example.org")
        window.log_line("hello")
        assert "hello" in window.log_box.toPlainText()
        window.apply_prefs("en", "light")
        assert window.page_ids()[0] == HOME and ProfileStore().get(profile.id).theme == "light"
        window._jump(2)
        assert window.current_page() == "health"
    finally:
        window.close()
        window.deleteLater()
        QApplication.processEvents()
        from diamante.core.i18n import set_language

        set_language("it")


def test_main_window_asks_a_password_that_is_not_saved(
    qapp, config_dir, admin_profile, monkeypatch
):
    from diamante.core import secrets
    from diamante.qt import password
    from diamante.qt.app import MainWindow

    store = ProfileStore()
    store.add(admin_profile.model_copy(update={"enabled_modules": ["health"]}))
    other = store.add(
        admin_profile.model_copy(
            update={"id": "00000000-0000-0000-0000-0000000000aa", "name": "lab-other"}
        )
    )
    shown: list[str] = []
    monkeypatch.setattr(
        password, "ask_password_dialog", lambda _p, name, _user: shown.append(name) or "typed"
    )
    secrets.forget_session()
    window = MainWindow(open_wizard=False)
    roles: list[str] = []
    monkeypatch.setattr(window, "detect_role", lambda: roles.append("role"))
    try:
        assert secrets.current_asker() is window.password_asker
        window.show()
        wait_until(qapp, lambda: window.home.loaded_once)
        QApplication.processEvents()
        assert shown == []  # nothing asked at start
        assert window.home.tiles_note.text().endswith(t("qt.home.password_asked"))
        # any page asks once; the role is then found
        assert secrets.require_password(admin_profile.id) == "typed"
        assert secrets.require_password(admin_profile.id) == "typed"
        wait_until(qapp, lambda: roles == ["role"])
        assert shown == ["lab-admin"] and not secrets.is_saved(admin_profile.id)
        # another active profile: the typed passwords are forgotten
        secrets.remember_session(other.id, "other")  # e.g. typed in its form
        window.select_profile(other.id)
        assert not secrets.has_password(admin_profile.id)
        assert secrets.session_password(other.id) == "other"  # the new profile's own stays
    finally:
        window.close()
        window.deleteLater()
        QApplication.processEvents()
        secrets.forget_session()
    assert secrets.current_asker() is None


def test_active_profile_changed_from_menu_profiles_only(qapp, config_dir, admin_profile):
    from diamante.qt.app import MainWindow
    from diamante.qt.profile_editor import ProfilesDialog

    store = ProfileStore()
    first = store.add(admin_profile)
    second = store.add(
        admin_profile.model_copy(
            update={"id": "00000000-0000-0000-0000-0000000000cc", "name": "lab-second"}
        )
    )
    window = MainWindow(open_wizard=False)
    try:
        assert window.profile_label.text() == first.name  # a label, not a drop-down
        assert window.profile_label.accessibleName()
        used: list[str] = []
        dialog = ProfilesDialog(
            None,
            store,
            lambda _p: None,
            active=lambda: window.current.id if window.current else None,
            on_use=lambda pid: used.append(pid) or window.select_profile(pid),
        )
        texts = [dialog.list.item(i).text() for i in range(dialog.list.count())]
        assert texts[0].startswith("✔ lab-admin") and t("dialog.profile_active") in texts[0]
        assert dialog.list.currentRow() == 0 and not dialog.use_btn.isEnabled()
        dialog.list.setCurrentRow(1)
        assert dialog.use_btn.isEnabled()
        dialog.use_btn.click()
        assert used == [second.id] and window.current.id == second.id
        assert window.profile_label.text() == "lab-second"
        # the palette opens Menu -> Profiles on that profile instead of switching
        opened: list[str | None] = []
        window.open_profiles = lambda selected_id=None: opened.append(selected_id)
        next(c for c in window.commands() if c.text.endswith(first.name)).run()
        assert opened == [first.id] and window.current.id == second.id
    finally:
        window.close()
        window.deleteLater()
        QApplication.processEvents()


def test_smoke_test_entry(qapp, config_dir, monkeypatch):
    """What the packaged ``Diamante --smoke-test`` runs: window + every page imported."""
    from diamante.qt import app as qt_app

    monkeypatch.setattr(qt_app.sys, "argv", ["Diamante", "--smoke-test"])
    with pytest.raises(SystemExit) as stop:
        qt_app.main()
    assert stop.value.code == 0


def test_qt_own_texts_follow_the_language(qapp):
    from PySide6.QtCore import QCoreApplication

    from diamante.qt.qttexts import translate_qt

    def copy() -> str:
        return QCoreApplication.translate("QWidgetTextControl", "&Copy")

    assert translate_qt("it") and copy() == "&Copia"
    assert translate_qt("en") and copy() == "&Copy"
