"""Main window of the Qt interface.

Left: navigation (Home, then the modules enabled in the profile; favourite pages first,
marked with ★). Top: profile selector, TLS / write-mode badges (icon + words), actions.
Ctrl+K opens the command palette; Ctrl+1…9 jump to a page. Recently used objects and
favourites are kept per profile (names only, see :mod:`diamante.core.recents`).

A module page is created by ``ModuleInfo.qt_factory(parent, app)``. The page can use
``app.current`` (profile), ``app.store``, ``app.log_line()``, ``app.remember(kind, name)``
and ``app.register_opener(kind, page_id, open_fn)`` so recent objects reopen in it.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from diamante import APP_NAME, TAGLINE, TRADEMARK_NOTICE, __version__
from diamante.core import paths, secrets
from diamante.core.connection import ConnectionReport, check_connection
from diamante.core.errors import ConfigError
from diamante.core.i18n import set_language, t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.recents import Item, Recents
from diamante.core.redact import install_log_redaction
from diamante.core.settings import AppSettings, load_settings, save_settings
from diamante.core.tls import is_insecure
from diamante.modules import ModuleInfo, enabled_for, load_builtin_modules
from diamante.qt import theme
from diamante.qt.about import DIAMOND_GLYPH, AboutDialog, SettingsDialog
from diamante.qt.palette import Command, open_palette
from diamante.qt.profile_editor import ProfileDialog, ProfilesDialog
from diamante.qt.widgets import Badge, ReadOnlyText, StatusLabel, error, muted, title_label
from diamante.qt.worker import run_in_background

log = logging.getLogger("diamante.qt")
HOME = "home"
PAGE = "page"  # recents kind of a module page
ROLE_ID = Qt.ItemDataRole.UserRole
ASSETS = Path(__file__).resolve().parent.parent / "assets"
KINDS = ("account", "dl", "cos", "calendar", "mailbox", "domain", "server")


class MainWindow(QMainWindow):
    def __init__(self, *, open_wizard: bool = True) -> None:
        super().__init__()
        load_builtin_modules()
        self.settings: AppSettings = load_settings()
        set_language(self.settings.language)
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(QIcon(str(ASSETS / "diamante.png")))
        self.resize(1200, 760)
        self.setMinimumSize(900, 560)
        self.store_error: str | None = None
        try:
            self.store = ProfileStore()
        except ConfigError as exc:
            # Keep the unreadable file untouched; new profiles go to a separate file.
            self.store_error = str(exc)
            self.store = ProfileStore(
                paths.config_dir() / "profiles.recovered.json", autoload=False
            )
        self.current: Profile | None = self._initial_profile()
        self.recents: Recents | None = None
        self.pages: dict[str, QWidget] = {}
        self.openers: dict[str, tuple[str, Callable[[str], None]]] = {}
        self._log: list[str] = []
        self._shortcuts: list[QShortcut] = []
        self._build()
        self._install_shortcuts()
        if self.store_error:
            QTimer.singleShot(200, lambda: error(self, self.store_error or ""))
        elif open_wizard and not self.store.all():
            QTimer.singleShot(300, self.open_wizard)

    # -- state ---------------------------------------------------------------
    def _initial_profile(self) -> Profile | None:
        profiles = self.store.all()
        if not profiles:
            return None
        if self.settings.last_profile_id:
            try:
                return self.store.get(self.settings.last_profile_id)
            except ConfigError:
                pass
        return profiles[0]

    def modules(self) -> list[ModuleInfo]:
        if self.current is None:
            return []
        return enabled_for(self.current.enabled_modules, is_admin=self.current.use_admin)

    # -- layout --------------------------------------------------------------
    def _build(self) -> None:
        self.recents = Recents(self.current.id) if self.current else None
        self.pages = {}
        self.openers = {}
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._build_top())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(230)
        self.sidebar.setAccessibleName(t("qt.navigation"))
        self.sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sidebar.customContextMenuRequested.connect(self._sidebar_menu)
        self.stack = QStackedWidget()
        body.addWidget(self.sidebar)
        body.addWidget(self.stack, 1)
        outer.addLayout(body, 1)
        self.setCentralWidget(root)

        self._build_status_bar()

        self._add_page(HOME, t("main.home_tab"), self._build_home())
        for module in self._ordered_modules():
            self._add_page(module.id, t(module.title_key), self._module_page(module))
        self.sidebar.currentRowChanged.connect(self._show_row)
        self.sidebar.setCurrentRow(0)
        self._refresh_badges()
        self._refresh_home_lists()

    def _build_status_bar(self) -> None:
        """Rebuilt with the window (the language may have changed)."""
        bar = QStatusBar()
        self.status = StatusLabel()
        self.status.set("", t("status.ready"))
        bar.addWidget(self.status, 1)
        notice = QLabel(TRADEMARK_NOTICE)
        notice.setProperty("role", "muted")
        bar.addPermanentWidget(notice)
        self.setStatusBar(bar)

    def _ordered_modules(self) -> list[ModuleInfo]:
        modules = self.modules()
        favourite = [m for m in modules if self._is_fav(PAGE, m.id)]
        return favourite + [m for m in modules if m not in favourite]

    def _is_fav(self, kind: str, name: str) -> bool:
        return self.recents is not None and self.recents.is_favourite(kind, name)

    def _build_top(self) -> QWidget:
        top = QWidget()
        row = QHBoxLayout(top)
        row.setContentsMargins(12, 8, 12, 8)
        brand = title_label(f"{DIAMOND_GLYPH} {APP_NAME}")
        row.addWidget(brand)
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(200)
        self.profile_combo.setAccessibleName(t("qt.profile"))
        for p in self.store.all():
            self.profile_combo.addItem(p.name, p.id)
        if self.current is not None:
            self.profile_combo.setCurrentIndex(self.profile_combo.findData(self.current.id))
        else:
            self.profile_combo.addItem(t("main.no_profile"), None)
        self.profile_combo.activated.connect(self._profile_chosen)
        row.addWidget(self.profile_combo)
        self.test_btn = QPushButton(t("menu.test_connection"))
        self.test_btn.clicked.connect(self.test_connection)
        row.addWidget(self.test_btn)
        self.badges = QHBoxLayout()
        row.addLayout(self.badges)
        row.addStretch(1)
        palette_btn = QPushButton(t("qt.palette") + "  (Ctrl+K)")
        palette_btn.clicked.connect(self.open_palette)
        row.addWidget(palette_btn)
        for key, slot in (
            ("menu.profiles", self.open_profiles),
            ("menu.settings", self.open_settings),
            ("menu.about", self.open_about),
        ):
            button = QPushButton(t(key))
            button.clicked.connect(slot)
            row.addWidget(button)
        return top

    def _build_home(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        tagline = QLabel(f"<i>{TAGLINE}</i>")
        layout.addWidget(tagline)
        layout.addWidget(muted(t("qt.welcome")))
        lists = QHBoxLayout()
        for attr, key in (("fav_list", "qt.favourites"), ("recent_list", "qt.recent")):
            box = QVBoxLayout()
            label = QLabel(f"<b>{t(key)}</b>")
            widget = QListWidget()
            widget.setAccessibleName(t(key))
            widget.itemActivated.connect(self._open_item)
            label.setBuddy(widget)
            box.addWidget(label)
            box.addWidget(widget)
            lists.addLayout(box)
            setattr(self, attr, widget)
        layout.addLayout(lists, 1)
        log_label = QLabel(f"<b>{t('qt.activity')}</b>")
        layout.addWidget(log_label)
        self.log_box = ReadOnlyText(wrap=True)
        self.log_box.setAccessibleName(t("qt.activity"))
        self.log_box.set_lines(self._log)
        log_label.setBuddy(self.log_box)
        layout.addWidget(self.log_box, 1)
        return page

    def _module_page(self, module: ModuleInfo) -> QWidget:
        factory = getattr(module, "qt_factory", None)
        if factory is None:
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.addWidget(title_label(t(module.title_key)))
            layout.addWidget(muted(t(module.description_key)))
            layout.addWidget(muted(t("qt.not_ported")))
            layout.addStretch(1)
            return page
        return factory(None, self)

    def _add_page(self, page_id: str, title: str, widget: QWidget) -> None:
        self.pages[page_id] = widget
        self.stack.addWidget(widget)
        star = "★ " if page_id != HOME and self._is_fav(PAGE, page_id) else ""
        item = QListWidgetItem(star + title)
        item.setData(ROLE_ID, page_id)
        item.setToolTip(title)
        self.sidebar.addItem(item)

    def _show_row(self, row: int) -> None:
        if row < 0:
            return
        page_id = self.sidebar.item(row).data(ROLE_ID)
        self.stack.setCurrentWidget(self.pages[page_id])

    def page_ids(self) -> list[str]:
        return [self.sidebar.item(i).data(ROLE_ID) for i in range(self.sidebar.count())]

    def show_page(self, page_id: str) -> bool:
        ids = self.page_ids()
        if page_id not in ids:
            return False
        self.sidebar.setCurrentRow(ids.index(page_id))
        return True

    def current_page(self) -> str:
        item = self.sidebar.currentItem()
        return item.data(ROLE_ID) if item else HOME

    def _install_shortcuts(self) -> None:
        def add(seq: str | QKeySequence, slot: Callable[[], None]) -> None:
            shortcut = QShortcut(QKeySequence(seq), self)
            shortcut.activated.connect(slot)
            self._shortcuts.append(shortcut)

        add("Ctrl+K", self.open_palette)
        for n in range(1, 10):
            add(f"Ctrl+{n}", lambda n=n: self._jump(n - 1))

    def _jump(self, row: int) -> None:
        if row < self.sidebar.count():
            self.sidebar.setCurrentRow(row)

    def _refresh_badges(self) -> None:
        while self.badges.count():
            widget = self.badges.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        p = self.current
        self.test_btn.setEnabled(p is not None)
        if p is None:
            return
        if is_insecure(p.tls_mode):
            self.badges.addWidget(Badge("danger", t("tls.insecure_badge")))
        if p.write_mode_enabled:
            self.badges.addWidget(Badge("warning", t("main.write_mode")))
        else:
            self.badges.addWidget(Badge("ok", t("main.read_only")))

    def badge_texts(self) -> list[str]:
        out = []
        for i in range(self.badges.count()):
            widget = self.badges.itemAt(i).widget()
            if isinstance(widget, QLabel):
                out.append(widget.text())
        return out

    def _rebuild(self) -> None:
        old = self.centralWidget()
        self._build()
        if old is not None:
            old.deleteLater()

    # -- recents and favourites ----------------------------------------------
    def _label(self, item: Item) -> str:
        if item.kind == PAGE:
            module = next((m for m in self.modules() if m.id == item.name), None)
            return f"{t('qt.page')}: {t(module.title_key) if module else item.name}"
        kind = t(f"qt.kind.{item.kind}") if item.kind in KINDS else item.kind
        return f"{kind}: {item.name}"

    def _refresh_home_lists(self) -> None:
        for widget, items in (
            (self.fav_list, self.recents.favourites() if self.recents else []),
            (self.recent_list, self.recents.recent() if self.recents else []),
        ):
            widget.clear()
            for item in items:
                entry = QListWidgetItem(self._label(item))
                entry.setData(ROLE_ID, item)
                widget.addItem(entry)
            if not items:
                widget.addItem(t("qt.empty_list"))

    def _open_item(self, entry: QListWidgetItem) -> None:
        item = entry.data(ROLE_ID)
        if isinstance(item, Item):
            self.open_object(item.kind, item.name)

    def remember(self, kind: str, name: str) -> None:
        """A module tells the window that an object was opened (names only are kept)."""
        if self.recents is None:
            return
        try:
            self.recents.add_recent(kind, name)
        except (ValueError, OSError) as exc:
            log.warning("Recent item not saved: %s", exc)
            return
        self._refresh_home_lists()

    def register_opener(self, kind: str, page_id: str, open_fn: Callable[[str], None]) -> None:
        self.openers[kind] = (page_id, open_fn)

    def open_object(self, kind: str, name: str) -> bool:
        if kind == PAGE:
            return self.show_page(name)
        target = self.openers.get(kind)
        if target is None:
            self.status.set("warning", t("qt.cannot_open", name=name))
            return False
        page_id, open_fn = target
        self.show_page(page_id)
        open_fn(name)
        return True

    def toggle_favourite(self, kind: str, name: str) -> bool:
        if self.recents is None:
            return False
        try:
            now = self.recents.toggle_favourite(kind, name)
        except (ValueError, OSError) as exc:
            self.status.set("danger", str(exc))
            return False
        self.status.set("ok", t("qt.fav_added" if now else "qt.fav_removed", name=name))
        if kind == PAGE:
            page = self.current_page()
            self._rebuild()
            self.show_page(page)
        else:
            self._refresh_home_lists()
        return now

    def _sidebar_menu(self, pos: Any) -> None:
        item = self.sidebar.itemAt(pos)
        if item is None or item.data(ROLE_ID) == HOME:
            return
        page_id = item.data(ROLE_ID)
        menu = QMenu(self)
        key = "qt.fav_remove" if self._is_fav(PAGE, page_id) else "qt.fav_add"
        action = QAction(t(key), menu)
        action.triggered.connect(lambda: self.toggle_favourite(PAGE, page_id))
        menu.addAction(action)
        menu.exec(self.sidebar.mapToGlobal(pos))

    # -- palette -------------------------------------------------------------
    def commands(self) -> list[Command]:
        cmds: list[Command] = []
        for page_id in self.page_ids():
            title = (
                t("main.home_tab")
                if page_id == HOME
                else t(next(m.title_key for m in self.modules() if m.id == page_id))
            )
            cmds.append(
                Command(title, lambda p=page_id: self.show_page(p), t("qt.cmd.open"), page_id)
            )
        for p in self.store.all():
            cmds.append(
                Command(p.name, lambda p=p: self.select_profile(p.id), t("qt.cmd.profile"), p.host)
            )
        if self.recents is not None:
            for item in self.recents.favourites() + self.recents.recent():
                cmds.append(
                    Command(
                        self._label(item),
                        lambda i=item: self.open_object(i.kind, i.name),
                        t("qt.cmd.reopen"),
                    )
                )
        page = self.current_page()
        if page != HOME:
            key = "qt.fav_remove" if self._is_fav(PAGE, page) else "qt.fav_add"
            cmds.append(Command(t(key), lambda: self.toggle_favourite(PAGE, page)))
        if self.recents is not None and self.recents.recent():
            cmds.append(Command(t("qt.clear_recent"), self.clear_recent))
        for key, slot in (
            ("menu.test_connection", self.test_connection),
            ("menu.profiles", self.open_profiles),
            ("menu.settings", self.open_settings),
            ("menu.about", self.open_about),
            ("qt.new_profile", self.open_wizard),
        ):
            cmds.append(Command(t(key), slot, t("qt.cmd.action")))
        return cmds

    def open_palette(self) -> None:
        open_palette(self, self.commands())

    def clear_recent(self) -> None:
        if self.recents is not None:
            self.recents.clear_recent()
            self._refresh_home_lists()

    # -- actions -------------------------------------------------------------
    def log_line(self, line: str) -> None:
        self._log.append(line)
        del self._log[:-500]
        self.log_box.append_line(line)

    def _profile_chosen(self, index: int) -> None:
        profile_id = self.profile_combo.itemData(index)
        if profile_id:
            self.select_profile(profile_id)

    def select_profile(self, profile_id: str) -> None:
        try:
            profile = self.store.get(profile_id)
        except ConfigError:
            return
        self.current = profile
        self.settings.last_profile_id = profile.id
        if (profile.language, profile.theme) != (self.settings.language, self.settings.theme):
            self.apply_prefs(profile.language, profile.theme, save_to_profile=False)
            return
        save_settings(self.settings)
        self._rebuild()

    def apply_prefs(self, language: str, theme_name: str, *, save_to_profile: bool = True) -> None:
        self.settings.language = language
        self.settings.theme = theme_name
        save_settings(self.settings)
        if save_to_profile and self.current is not None:
            self.current = self.store.update(
                self.current.model_copy(update={"language": language, "theme": theme_name})
            )
        set_language(language)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            theme.apply(app, theme_name)
        self._rebuild()

    def profiles_changed(self, profile: Profile | None) -> None:
        if profile is not None:
            self.current = profile
            self.settings.last_profile_id = profile.id
            save_settings(self.settings)
        elif self.current is not None:
            try:
                self.current = self.store.get(self.current.id)
            except ConfigError:
                self.current = self._initial_profile()
        else:
            self.current = self._initial_profile()
        self._rebuild()

    def open_wizard(self) -> None:
        ProfileDialog(
            self,
            self.store,
            require_test=True,
            intro=t("dialog.wizard_intro"),
            on_saved=self.profiles_changed,
        ).exec()

    def open_profiles(self) -> None:
        ProfilesDialog(self, self.store, self.profiles_changed).exec()

    def open_settings(self) -> None:
        SettingsDialog(self, self.settings.language, self.settings.theme, self.apply_prefs).exec()

    def open_about(self) -> None:
        AboutDialog(self).exec()

    def test_connection(self) -> None:
        profile = self.current
        if profile is None:
            return
        self.test_btn.setEnabled(False)
        self.status.set("busy", t("conn.testing"))

        def done(report: ConnectionReport | None, err: BaseException | None) -> None:
            self.test_btn.setEnabled(True)
            if err is not None or report is None:
                kind, text = "danger", t("conn.err.server", detail=str(err))
            elif report.ok:
                kind, text = "ok", t("conn.ok", version=report.version or "?", mode=report.mode)
            else:
                kind, text = "danger", t(f"conn.err.{report.error_kind}", detail=report.message)
            self.status.set(kind, text)
            self.log_line(f"[{profile.name}] {text}")

        run_in_background(
            self,
            lambda: check_connection(profile, lambda: secrets.require_password(profile.id)),
            done,
        )


def create_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
        app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    theme.apply(app, load_settings().theme)
    return app


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    install_log_redaction()
    app = create_app()
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
