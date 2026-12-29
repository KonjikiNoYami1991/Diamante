"""Main window of the Qt interface.

Left: navigation tree (Overview, then the enabled modules in collapsible groups — see
:mod:`diamante.qt.navigation`; favourite pages in their own group at the top). Top:
profile selector, TLS / write-mode badges (icon + words), global search (Ctrl+F),
command palette (Ctrl+K), connection test and the menu. Ctrl+1…9 jump to a page.
Recently used objects and favourites are kept per profile (names only, see
:mod:`diamante.core.recents`).

A module page is created by ``ModuleInfo.qt_factory(parent, app)``. The page can use
``app.current`` (profile), ``app.store``, ``app.log_line()``, ``app.remember(kind, name)``
and ``app.register_opener(kind, page_id, open_fn)`` so recent objects reopen in it.
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize, QStringListModel, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QFocusEvent,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QShortcut,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCompleter,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diamante import APP_NAME, TRADEMARK_NOTICE, __version__
from diamante.core import paths, secrets
from diamante.core.connection import ConnectionReport, check_connection
from diamante.core.errors import ConfigError
from diamante.core.i18n import set_language, t, tr
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.recents import Item, Recents
from diamante.core.redact import install_log_redaction
from diamante.core.role import RoleReport, connection_text, detect_role, role_label, role_summary
from diamante.core.scope import scope_of
from diamante.core.settings import (
    TEXT_SCALE_MAX,
    TEXT_SCALE_MIN,
    TEXT_SCALE_STEP,
    AppSettings,
    load_settings,
    save_settings,
)
from diamante.core.tls import is_insecure
from diamante.modules import ModuleInfo, enabled_for, load_builtin_modules
from diamante.qt import icons, theme
from diamante.qt.about import DIAMOND_GLYPH, AboutDialog, SettingsDialog
from diamante.qt.home import HomePage
from diamante.qt.navigation import GROUP_ICONS, arrange, group_of
from diamante.qt.objects import COMPARABLE, pick_object
from diamante.qt.palette import Command, matches, open_palette
from diamante.qt.password import PasswordAsker
from diamante.qt.profile_editor import ProfileDialog, ProfilesDialog
from diamante.qt.qttexts import translate_qt
from diamante.qt.search import DirectorySearch, Target, row_text, target_of
from diamante.qt.widgets import Badge, StatusLabel, error, muted, title_label
from diamante.qt.worker import run_in_background

log = logging.getLogger("diamante.qt")
HOME = "home"
BREADCRUMB_SEP = "  \u203a  "  # single right-pointing angle quotation mark
# "New" menu of the top bar: (page, method of the page that starts the creation)
NEW_ACTIONS = (
    ("accounts", "new_account"),
    ("onboarding", "focus_person"),
    ("lists", "new_list"),
    ("resources", "new_resource"),
    ("domains", "new_domain"),
    ("domains", "new_cos"),
)
PAGE = "page"  # recents kind of a module page
SEARCH_COMMANDS = 6  # pages and actions offered under the search box
ROLE_ID = Qt.ItemDataRole.UserRole
ROLE_GROUP = Qt.ItemDataRole.UserRole + 1
ASSETS = Path(__file__).resolve().parent.parent / "assets"
KINDS = (
    "account",
    "dl",
    "resource",
    "cos",
    "calendar",
    "mailbox",
    "domain",
    "server",
    "whohas",
    "reverse",
)


class TopSearch(QLineEdit):
    """The search box of the top bar. Qt style sheets do not change the colour of the
    placeholder with ``:focus``, so a property says that the box is on its light side."""

    def focusInEvent(self, event: QFocusEvent) -> None:
        self._mark(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        self._mark(False)
        super().focusOutEvent(event)

    def _mark(self, active: bool) -> None:
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)


class MainWindow(QMainWindow):
    def __init__(self, *, open_wizard: bool = True) -> None:
        super().__init__()
        load_builtin_modules()
        self.settings: AppSettings = load_settings()
        set_language(self.settings.language)
        translate_qt(self.settings.language)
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
        self.duplicators: dict[str, tuple[str, Callable[[str], None]]] = {}
        self._log: list[tuple[str, str]] = []  # (time, line)
        self._shortcuts: list[QShortcut] = []
        # search box: row text -> what it opens; directory results for directory_text
        self.search_targets: dict[str, Target] = {}
        self.search_commands: dict[str, Command] = {}  # pages and actions found
        self.directory_text = ""
        self.directory_entries: list[Any] = []
        self._last_opened: tuple[str, float] = ("", 0.0)
        self._shown_once = False
        self._role_checked = False  # a role check ran for the active profile
        self._role_busy = False  # a role check (or Test connection) is running
        # A profile that does not save its password: asked here, from any page or thread.
        self.password_asker = PasswordAsker(self, self.store)
        self.password_asker.typed.connect(self._password_typed)
        secrets.set_asker(self.password_asker)
        self.directory = DirectorySearch(self, self.show_directory_results, self._search_error)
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
        self.directory.set_profile(self.current)
        self.directory_text, self.directory_entries = "", []
        self.recents = Recents(self.current.id) if self.current else None
        self.pages = {}
        self.openers = {}
        self.duplicators = {}
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_top())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        # Primary bar (one button per section, icon + words), then the secondary bar
        # (the pages of that section) and the page with its breadcrumb.
        self.rail = QWidget()
        self.rail.setObjectName("rail")
        self.rail.setAccessibleName(t("qt.navigation"))
        self.rail_layout = QVBoxLayout(self.rail)
        self.rail_layout.setContentsMargins(4, 8, 4, 8)
        self.rail_layout.setSpacing(4)
        self.rail_group = QButtonGroup(self)
        self.rail_group.setExclusive(True)
        self.rail_buttons: dict[str, QToolButton] = {}
        self.last_page: dict[str, str] = {}
        body.addWidget(self.rail)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.sidebar = QTreeWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setHeaderHidden(True)
        self.sidebar.setMinimumWidth(196)
        self.sidebar.setAccessibleName(t("qt.navigation"))
        self.sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sidebar.customContextMenuRequested.connect(self._sidebar_menu)
        self.stack = QStackedWidget()
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(12, 8, 0, 0)
        content_layout.setSpacing(2)
        self.breadcrumb = QLabel()
        self.breadcrumb.setObjectName("breadcrumb")
        self.breadcrumb.setProperty("role", "muted")
        self.breadcrumb.setAccessibleName(t("qt.breadcrumb"))
        content_layout.addWidget(self.breadcrumb)
        content_layout.addWidget(self.stack, 1)
        self.sidebar.setMaximumWidth(320)
        # one section at a time: its name is the title, its pages always shown
        self.sidebar.setRootIsDecorated(False)
        self.sidebar.setItemsExpandable(False)
        self.sidebar.setIndentation(6)
        split.addWidget(self.sidebar)
        split.addWidget(content)
        split.setStretchFactor(1, 1)
        split.setSizes([200, 1000])
        body.addWidget(split, 1)
        outer.addLayout(body, 1)
        self.setCentralWidget(root)

        self._build_status_bar()

        self.home = HomePage(self)
        self.fav_list = self.home.fav_list
        self.recent_list = self.home.recent_list
        self.log_box = self.home.log_box
        self.log_box.set_rows(self._log)
        for widget in (self.fav_list, self.recent_list):
            widget.itemActivated.connect(self._open_item)
            widget.customContextMenuRequested.connect(
                lambda pos, w=widget: self._home_list_menu(w, pos)
            )
            delete = QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), widget)
            delete.setContext(Qt.ShortcutContext.WidgetShortcut)
            delete.activated.connect(lambda w=widget: self._remove_current(w))
        self.home.clear_recent_btn.clicked.connect(lambda _c=False: self.clear_recent())
        self.home.clear_log_btn.clicked.connect(lambda _c=False: self.clear_log())
        self._add_page(HOME, t("qt.home.title"), self.home, None)
        self._add_rail_button(HOME, t("qt.home.title"), t("qt.home.title"))
        modules = {m.id: m for m in self.modules()}
        favourites = [m for m in modules if self._is_fav(PAGE, m)]
        collapsed = set(self.settings.collapsed_groups)
        for group, page_ids in arrange(list(modules), favourites):
            icon = GROUP_ICONS.get(group, "")
            head = QTreeWidgetItem([f"{icon} {t(f'qt.group.{group}')}".strip()])
            head.setData(0, ROLE_GROUP, group)
            head.setFlags(Qt.ItemFlag.ItemIsEnabled)
            font = head.font(0)
            font.setBold(True)
            head.setFont(0, font)
            self.sidebar.addTopLevelItem(head)
            for page_id in page_ids:
                module = modules[page_id]
                self._add_page(page_id, t(module.title_key), self._module_page(module), head)
            head.setExpanded(group not in collapsed)
            self._add_rail_button(group, t(f"qt.rail.{group}"), t(f"qt.group.{group}"))
        self.rail_layout.addStretch(1)
        self._fill_new_menu()
        self.sidebar.itemExpanded.connect(lambda item: self._group_toggled(item, True))
        self.sidebar.itemCollapsed.connect(lambda item: self._group_toggled(item, False))
        self.sidebar.currentItemChanged.connect(self._show_item)
        self.sidebar.setCurrentItem(self.sidebar.topLevelItem(0))
        self.home.set_quick_actions(self.quick_actions(), self.quick_groups())
        self.home.set_tasks()
        self.home.update_availability()
        self._refresh_badges()
        self._refresh_home_lists()

    def _build_status_bar(self) -> None:
        """Rebuilt with the window (the language may have changed)."""
        bar = QStatusBar()
        self.status = StatusLabel()
        self.status.set("", t("status.ready"))
        bar.addWidget(self.status, 1)
        notice = QLabel(tr(TRADEMARK_NOTICE))
        notice.setProperty("role", "muted")
        bar.addPermanentWidget(notice)
        self.setStatusBar(bar)

    def _is_fav(self, kind: str, name: str) -> bool:
        return self.recents is not None and self.recents.is_favourite(kind, name)

    def _build_top(self) -> QWidget:
        top = QWidget()
        top.setObjectName("topBar")
        top.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(top)
        row.setContentsMargins(14, 8, 12, 8)
        brand = QLabel(f"{DIAMOND_GLYPH} {APP_NAME}")
        brand.setProperty("role", "brand")
        row.addWidget(brand)
        # the active profile: changed from Menu -> Profiles only (maintainer, 2026-12-11)
        self.profile_label = QLabel(
            self.current.name if self.current is not None else t("main.no_profile")
        )
        self.profile_label.setProperty("role", "profile")
        self.profile_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        tip = t("qt.profile_active_tip")
        if self.current is not None:
            tip = f"{self.current.username} @ {self.current.host}\n{tip}"
        self.profile_label.setToolTip(tip)
        self.profile_label.setAccessibleName(t("qt.profile"))
        self.profile_label.setAccessibleDescription(tip)
        row.addWidget(self.profile_label)
        self.badges = QHBoxLayout()
        row.addLayout(self.badges)
        row.addStretch(1)
        self.search = TopSearch()
        self.search.setPlaceholderText(t("qt.search_hint"))
        self.search.setAccessibleName(t("qt.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.search.setMaximumWidth(620)
        self.search.setToolTip(t("qt.search_tip"))
        self.search.returnPressed.connect(lambda: self.global_search(self.search.text()))
        self.search.textEdited.connect(self._search_edited)
        self.completer_model = QStringListModel(self)
        # The rows are chosen here (recent objects + directory results), not filtered by Qt.
        completer = QCompleter(self.completer_model, self)
        completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        completer.setMaxVisibleItems(15)
        completer.activated[str].connect(self.open_search_row)
        self.search.setCompleter(completer)
        self.completer = completer
        row.addWidget(self.search, 6)
        row.addStretch(1)
        p = theme.current()
        self.new_btn = QToolButton()
        self.new_btn.setObjectName("newButton")
        self.new_btn.setText(t("qt.new"))
        self.new_btn.setIcon(icons.icon("plus", p.highlight_text))
        self.new_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.new_btn.setAccessibleName(t("qt.new"))
        self.new_btn.setToolTip(t("qt.new_tip"))
        self.new_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.new_menu = QMenu(self.new_btn)
        self.new_btn.setMenu(self.new_menu)
        row.addWidget(self.new_btn)
        menu_btn = QToolButton()
        menu_btn.setText("☰ " + t("qt.menu"))
        menu_btn.setAccessibleName(t("qt.menu"))
        menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(menu_btn)
        self.test_btn = menu.addAction(t("menu.test_connection"), self.test_connection)
        menu.addAction(t("qt.palette") + "\tCtrl+K", self.open_palette)
        menu.addSeparator()
        for key, slot in (
            ("qt.new_profile", self.open_wizard),
            ("menu.profiles", self.open_profiles),
            ("menu.settings", self.open_settings),
            ("menu.about", self.open_about),
        ):
            menu.addAction(t(key), slot)
        menu.addSeparator()
        for key, step in (("qt.text.bigger", 1), ("qt.text.smaller", -1), ("qt.text.normal", 0)):
            menu.addAction(t(key), lambda step=step: self.text_size(step))
        menu_btn.setMenu(menu)
        row.addWidget(menu_btn)
        return top

    def _fill_new_menu(self) -> None:
        """ "New" in the top bar: create an object from wherever you are."""
        self.new_menu.clear()
        for page_id, method in NEW_ACTIONS:
            page = self.pages.get(page_id)
            slot = getattr(page, method, None)
            if slot is None:
                continue

            def run(p: str = page_id, s: Callable[[], None] = slot) -> None:
                self.show_page(p)
                s()

            key = f"qt.new.{page_id}.{method}"  # a page with more than one entry
            label = t(key) if t(key) != key else t(f"qt.new.{page_id}")
            self.new_menu.addAction(label, run)
        self.new_btn.setEnabled(not self.new_menu.isEmpty())

    def is_delegated(self) -> bool:
        return self.current is not None and self.current.detected_role == "delegated"

    def _module_page(self, module: ModuleInfo) -> QWidget:
        factory = getattr(module, "qt_factory", None)
        if module.global_only and self.is_delegated():
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.addWidget(title_label(t(module.title_key)))
            layout.addWidget(muted(t(module.description_key)))
            reason = StatusLabel()
            reason.set("info", t("role.global_only"))
            reason.setWordWrap(True)
            layout.addWidget(reason)
            layout.addStretch(1)
            page.setProperty("global_only", True)
            return page
        if factory is None:
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.addWidget(title_label(t(module.title_key)))
            layout.addWidget(muted(t(module.description_key)))
            layout.addWidget(muted(t("qt.not_ported")))
            layout.addStretch(1)
            return page
        return factory(None, self)

    def _add_page(
        self, page_id: str, title: str, widget: QWidget, parent: QTreeWidgetItem | None
    ) -> None:
        self.pages[page_id] = widget
        self.stack.addWidget(widget)
        item = QTreeWidgetItem([title])
        item.setData(0, ROLE_ID, page_id)
        item.setToolTip(0, title)
        if parent is None:
            self.sidebar.addTopLevelItem(item)
        else:
            parent.addChild(item)

    def _page_items(self) -> list[QTreeWidgetItem]:
        out: list[QTreeWidgetItem] = []
        for i in range(self.sidebar.topLevelItemCount()):
            top = self.sidebar.topLevelItem(i)
            if top.data(0, ROLE_ID):
                out.append(top)
            out += [top.child(j) for j in range(top.childCount())]
        return out

    def _show_item(self, item: QTreeWidgetItem | None, _previous: Any = None) -> None:
        if item is None:
            return
        page_id = item.data(0, ROLE_ID)
        if page_id:
            self.stack.setCurrentWidget(self.pages[page_id])
            self._sync_nav(page_id)

    # -- primary bar ---------------------------------------------------------
    def _add_rail_button(self, section: str, label: str, full: str) -> None:
        """``label``: short words under the icon; ``full``: tooltip and accessible name."""
        p = theme.current()
        btn = QToolButton()
        btn.setObjectName("railButton")
        btn.setText(label)
        btn.setToolTip(full)
        btn.setAccessibleName(full)
        btn.setCheckable(True)
        btn.setIcon(icons.icon(section, p.text, p.highlight_text))
        btn.setIconSize(QSize(26, 26))
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        btn.setFixedWidth(88)
        btn.clicked.connect(lambda _c=False, s=section: self.open_section(s))
        self.rail_group.addButton(btn)
        self.rail_layout.addWidget(btn)
        self.rail_buttons[section] = btn

    def open_section(self, section: str) -> None:
        """Show a section: the page last opened there, otherwise its first page."""
        if section == HOME:
            self.show_page(HOME)
            return
        wanted = self.last_page.get(section)
        pages = [p for p in self.page_ids() if self.page_group(p) == section]
        if pages:
            self.show_page(wanted if wanted in pages else pages[0])

    def _sync_nav(self, page_id: str) -> None:
        """Primary bar, secondary bar and breadcrumb follow the page shown."""
        section = self.page_group(page_id) or HOME
        if section != HOME:
            self.last_page[section] = page_id
        btn = self.rail_buttons.get(section)
        if btn is not None:
            btn.setChecked(True)
        for i in range(self.sidebar.topLevelItemCount()):
            top = self.sidebar.topLevelItem(i)
            top.setHidden(top.data(0, ROLE_GROUP) != section)
            if top.data(0, ROLE_GROUP) == section:
                top.setExpanded(True)
        self.sidebar.setVisible(section != HOME)
        title = self.page_title(page_id)
        crumbs = [t(f"qt.group.{section}"), title] if section != HOME else [title]
        self.breadcrumb.setText(BREADCRUMB_SEP.join(crumbs))

    def _group_toggled(self, item: QTreeWidgetItem, expanded: bool) -> None:
        group = item.data(0, ROLE_GROUP)
        if not group:
            return
        collapsed = set(self.settings.collapsed_groups)
        changed = (group in collapsed) == expanded
        if expanded:
            collapsed.discard(group)
        else:
            collapsed.add(group)
        if changed:
            self.settings.collapsed_groups = sorted(collapsed)
            save_settings(self.settings)

    def page_ids(self) -> list[str]:
        return [item.data(0, ROLE_ID) for item in self._page_items()]

    def show_page(self, page_id: str) -> bool:
        for item in self._page_items():
            if item.data(0, ROLE_ID) == page_id:
                parent = item.parent()
                if parent is not None and not parent.isExpanded():
                    parent.setExpanded(True)
                self.sidebar.setCurrentItem(item)
                return True
        return False

    def current_page(self) -> str:
        item = self.sidebar.currentItem()
        return (item.data(0, ROLE_ID) if item else None) or HOME

    def page_group(self, page_id: str) -> str | None:
        for item in self._page_items():
            if item.data(0, ROLE_ID) == page_id:
                parent = item.parent()
                return parent.data(0, ROLE_GROUP) if parent is not None else None
        return None

    def _install_shortcuts(self) -> None:
        def add(seq: str | QKeySequence, slot: Callable[[], None]) -> None:
            shortcut = QShortcut(QKeySequence(seq), self)
            shortcut.activated.connect(slot)
            self._shortcuts.append(shortcut)

        add("Ctrl+K", self.open_palette)
        add(QKeySequence.StandardKey.ZoomIn, lambda: self.text_size(1))
        add("Ctrl+=", lambda: self.text_size(1))
        add(QKeySequence.StandardKey.ZoomOut, lambda: self.text_size(-1))
        add("Ctrl+0", lambda: self.text_size(0))
        add(QKeySequence.StandardKey.Find, self.focus_search)
        for n in range(1, 10):
            add(f"Ctrl+{n}", lambda n=n: self._jump(n - 1))

    def _jump(self, index: int) -> None:
        ids = self.page_ids()
        if index < len(ids):
            self.show_page(ids[index])

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._shown_once:
            self._shown_once = True
            QTimer.singleShot(200, self.detect_role)
        if not self.home.loaded_once and self.home.available():
            self.home.loaded_once = True
            if self.current is not None and secrets.has_password(self.current.id):
                QTimer.singleShot(400, self.home.refresh)
            else:  # not saved: asked when the user presses Refresh, not at start
                self.home.tiles_note.set("info", t("qt.home.password_asked"))

    def _refresh_badges(self) -> None:
        while self.badges.count():
            widget = self.badges.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        p = self.current
        self.test_btn.setEnabled(p is not None)
        if p is None:
            return
        role = Badge(
            "warning" if p.detected_role is None else "ok",
            role_label(p.detected_role),
        )
        role.setToolTip(
            role_summary(
                p.detected_role,
                p.role_checked_at,
                p.role_domains,
                all_domains=p.role_all_domains,
            )
        )
        role.setAccessibleDescription(role.toolTip())
        self.badges.addWidget(role)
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

    def shutdown_pages(self) -> None:
        for page in self.pages.values():
            stop = getattr(page, "shutdown", None)
            if stop is not None:
                stop()

    def closeEvent(self, event: Any) -> None:
        self.shutdown_pages()
        if secrets.current_asker() is self.password_asker:
            secrets.set_asker(None)
        super().closeEvent(event)

    def _rebuild(self) -> None:
        self.shutdown_pages()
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

    def _refresh_completer(self) -> None:
        self._fill_completer(self.search.text())

    def _fill_completer(self, text: str) -> None:
        """Rows under the search box: matching favourites and recent objects first, then
        the directory results for this text (admin profiles, M17a)."""
        needle = text.strip().lower()
        targets: dict[str, Target] = {}
        if self.recents is not None:
            for item in self.recents.favourites() + self.recents.recent():
                if item.kind != PAGE and needle in item.name.lower():
                    targets.setdefault(self._label(item), Target(item.kind, item.name))
        if needle and self.directory_text.lower() == needle:
            seen = {(x.kind, x.name.lower()) for x in targets.values()}
            for entry in self.directory_entries:
                target = target_of(entry)
                if entry.kind != "alias" and (target.kind, target.name.lower()) in seen:
                    continue  # already offered as a recent object
                targets.setdefault(row_text(entry), target)
        self.search_targets = targets
        # then the pages and the actions whose words match: one box finds everything
        found: dict[str, Command] = {}
        if len(needle) >= 2:
            for command in self.commands():
                if command.group == t("qt.cmd.reopen") or command.text in targets:
                    continue  # recent objects are already above
                if matches(command, needle):
                    found.setdefault(command.text, command)
                if len(found) == SEARCH_COMMANDS:
                    break
        self.search_commands = found
        self.completer_model.setStringList([*targets, *found])

    def _search_edited(self, text: str) -> None:
        self._fill_completer(text)
        self.directory.text_changed(text)

    def show_directory_results(self, text: str, entries: list[Any]) -> None:
        if text != self.search.text().strip():
            return  # the box changed meanwhile
        self.directory_text, self.directory_entries = text, entries
        self._fill_completer(text)
        self.status.set("info", t("qt.search_found", count=len(entries), text=text))
        if self.search.hasFocus() and self.search_targets:
            self.completer.complete()

    def _search_error(self, message: str) -> None:
        self.status.set("warning", message)

    def open_search_row(self, row: str) -> bool:
        """A row of the search list was chosen (or typed exactly and Enter pressed)."""
        target = self.search_targets.get(row)
        command = self.search_commands.get(row)
        if target is None and command is None:
            return False
        last, when = self._last_opened
        if last == row and time.monotonic() - when < 1.0:
            return True  # the completer and Enter both report the same choice
        self._last_opened = (row, time.monotonic())
        if target is None:
            QTimer.singleShot(0, self.search.clear)
            command.run()
            return True
        QTimer.singleShot(0, lambda: self.search.setText(target.name))
        return self.open_target(target)

    def open_target(self, target: Target) -> bool:
        """Open an object in its page; what has no page of its own opens in Find."""
        if target.kind in self.openers:
            return self.open_object(target.kind, target.name)
        if "find" in self.openers:
            return self.open_object("find", target.name)
        return self.open_object(target.kind, target.name)  # reports "cannot open"

    def _refresh_home_lists(self) -> None:
        self._refresh_completer()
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
        self.home.clear_recent_btn.setEnabled(bool(self.recents and self.recents.recent()))

    def _open_item(self, entry: QListWidgetItem) -> None:
        item = entry.data(ROLE_ID)
        if isinstance(item, Item):
            self.open_object(item.kind, item.name)

    def _home_list_menu(self, widget: Any, pos: Any) -> None:
        entry = widget.itemAt(pos)
        item = entry.data(ROLE_ID) if entry is not None else None
        menu = QMenu(self)
        if isinstance(item, Item):
            menu.addAction(t("qt.item_open"), lambda: self.open_object(item.kind, item.name))
            key = "qt.fav_item_remove" if widget is self.fav_list else "qt.recent_remove"
            menu.addAction(t(key), lambda: self.remove_from_list(widget, item))
        if widget is self.recent_list and self.recents is not None and self.recents.recent():
            menu.addAction(t("qt.clear_recent"), self.clear_recent)
        if not menu.isEmpty():
            menu.exec(widget.viewport().mapToGlobal(pos))

    def _remove_current(self, widget: Any) -> None:
        entry = widget.currentItem()
        item = entry.data(ROLE_ID) if entry is not None else None
        if isinstance(item, Item):
            self.remove_from_list(widget, item)

    def remove_from_list(self, widget: Any, item: Item) -> None:
        """Take one object out of Favourites or Recently used (names kept on this computer
        only; nothing changes on the server)."""
        if self.recents is None:
            return
        if widget is self.fav_list:
            if self.recents.is_favourite(item.kind, item.name):
                self.toggle_favourite(item.kind, item.name)
            return
        try:
            removed = self.recents.remove_recent(item.kind, item.name)
        except OSError as exc:
            self.status.set("danger", str(exc))
            return
        if removed:
            self.status.set("ok", t("qt.removed_from_list", name=item.name))
            self._refresh_home_lists()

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

    def register_opener(
        self, kind: str, page_id: str, open_fn: Callable[[str], None], *, fallback: bool = False
    ) -> None:
        """``fallback``: used only while no page of that kind registers its own opener
        (e.g. Find opens lists when the Lists page is not enabled)."""
        if fallback:
            self.openers.setdefault(kind, (page_id, open_fn))
            return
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

    # -- the same actions for every object (see diamante.qt.objects) ----------------
    def can_compare(self, kind: str) -> bool:
        return kind in COMPARABLE and hasattr(self.pages.get("compare"), "compare_objects")

    def compare_objects(self, kind: str, names: list[str]) -> bool:
        """Put objects of one kind side by side in the Compare page. With one name
        only, the other is asked first (searching while typing)."""
        if not self.can_compare(kind):
            self.status.set("warning", t("obj.no_compare"))
            return False
        names = list(dict.fromkeys(n for n in names if n))
        if len(names) == 1:
            other = pick_object(self, kind, t("obj.compare_with", name=names[0]), exclude=names[0])
            if not other:
                return False
            names.append(other)
        self.show_page("compare")
        self.pages["compare"].compare_objects(kind, names[:4])
        return True

    def register_duplicator(self, kind: str, page_id: str, fn: Callable[[str], None]) -> None:
        """A page says it can make a copy of an object of ``kind`` (``fn(name)`` opens
        its form; the plan is confirmed there)."""
        self.duplicators[kind] = (page_id, fn)

    def can_duplicate(self, kind: str) -> bool:
        return kind in self.duplicators

    def duplicate_object(self, kind: str, name: str = "") -> bool:
        """Start a copy of an object; without a name the model is asked first."""
        target = self.duplicators.get(kind)
        if target is None:
            self.status.set("warning", t("qt.cannot_open", name=name or kind))
            return False
        if not name:
            name = pick_object(self, kind, t(f"obj.duplicate_pick.{kind}")) or ""
            if not name:
                return False
        page_id, fn = target
        self.show_page(page_id)
        fn(name)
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
        if item is None or item.data(0, ROLE_ID) in (None, HOME):
            return
        page_id = item.data(0, ROLE_ID)
        menu = QMenu(self)
        key = "qt.fav_remove" if self._is_fav(PAGE, page_id) else "qt.fav_add"
        action = QAction(t(key), menu)
        action.triggered.connect(lambda: self.toggle_favourite(PAGE, page_id))
        menu.addAction(action)
        menu.exec(self.sidebar.viewport().mapToGlobal(pos))

    # -- search, quick actions and palette ------------------------------------
    def focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def global_search(self, text: str) -> bool:
        """Open what the text names: a recent / favourite object, an address (account
        card), otherwise the command palette pre-filled with the text."""
        if self.open_search_row(text):
            return True
        text = text.strip()
        if not text:
            return False
        if self.recents is not None:
            for item in self.recents.favourites() + self.recents.recent():
                if item.name.lower() == text.lower() and item.kind != PAGE:
                    return self.open_object(item.kind, item.name)
        if "@" in text and "account" in self.openers:
            return self.open_object("account", text)
        rows = self.completer_model.stringList()
        if rows and self.search.text().strip() == text:
            return self.open_search_row(rows[0])  # Enter: the first thing found
        if "find" in self.openers and self.current is not None and self.current.use_admin:
            return self.open_object("find", text)  # look for it in the whole directory
        open_palette(self, self.commands(), text)
        return False

    def quick_actions(self) -> list[tuple[str, Callable[[], None]]]:
        """Shortcuts of the module pages: each opens its page first, then runs."""
        out: list[tuple[str, Callable[[], None]]] = []
        for page_id in self.page_ids():
            page = self.pages.get(page_id)
            actions = getattr(page, "quick_actions", None)
            if page_id == HOME or actions is None:
                continue
            for label, slot in actions():

                def run(p: str = page_id, s: Callable[[], None] = slot) -> None:
                    self.show_page(p)
                    s()

                out.append((label, run))
        return out

    def quick_groups(self) -> list[str]:
        """The sidebar group of each quick action, in the order of `quick_actions`."""
        out: list[str] = []
        for page_id in self.page_ids():
            actions = getattr(self.pages.get(page_id), "quick_actions", None)
            if page_id == HOME or actions is None:
                continue
            out.extend(group_of(page_id) for _ in actions())
        return out

    def page_title(self, page_id: str) -> str:
        if page_id == HOME:
            return t("qt.home.title")
        module = next((m for m in self.modules() if m.id == page_id), None)
        return t(module.title_key) if module else page_id

    def commands(self) -> list[Command]:
        cmds: list[Command] = []
        for page_id in self.page_ids():
            group = self.page_group(page_id)
            keywords = " ".join(x for x in (page_id, t(f"qt.group.{group}") if group else "") if x)
            cmds.append(
                Command(
                    self.page_title(page_id),
                    lambda p=page_id: self.show_page(p),
                    t("qt.cmd.open"),
                    keywords,
                )
            )
        for label, slot in self.quick_actions():
            cmds.append(Command(label, slot, t("qt.cmd.action")))
        for p in self.store.all():
            cmds.append(
                Command(p.name, lambda p=p: self.open_profiles(p.id), t("qt.cmd.profile"), p.host)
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
        if self._log:
            cmds.append(Command(t("qt.clear_log"), self.clear_log))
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

    def clear_log(self) -> None:
        """Empty the activity log shown in the window (the audit log is not touched)."""
        self._log.clear()
        self.log_box.set_lines([])

    # -- actions -------------------------------------------------------------
    def log_line(self, line: str) -> None:
        when = datetime.now().strftime("%H:%M:%S")
        self._log.append((when, line))
        del self._log[:-500]
        self.log_box.append_line(line, when)

    def _set_current(self, profile: Profile | None) -> None:
        """Change the active profile; the passwords typed this session are forgotten
        when it is another profile (like closing a FileZilla connection)."""
        if (self.current and self.current.id) != (profile and profile.id):
            # the new profile's own (e.g. typed in its form just now) is kept
            kept = secrets.session_password(profile.id) if profile is not None else None
            secrets.forget_session()
            if kept and profile is not None:
                secrets.remember_session(profile.id, kept)
            self._role_checked = False
        self.current = profile

    def select_profile(self, profile_id: str) -> None:
        try:
            profile = self.store.get(profile_id)
        except ConfigError:
            return
        self._set_current(profile)
        self.settings.last_profile_id = profile.id
        if (profile.language, profile.theme) != (self.settings.language, self.settings.theme):
            self.apply_prefs(profile.language, profile.theme, save_to_profile=False)
            self.detect_role()
            return
        save_settings(self.settings)
        self._rebuild()
        self.detect_role()

    def text_size(self, step: int) -> None:
        """Bigger (1), smaller (-1) or normal (0) text in the whole window (Ctrl +, Ctrl -,
        Ctrl 0, and the Menu); kept in the settings. Nothing is rebuilt: what is shown
        stays."""
        scale = 100 if step == 0 else self.settings.text_scale + step * TEXT_SCALE_STEP
        scale = min(max(scale, TEXT_SCALE_MIN), TEXT_SCALE_MAX)
        self.settings.text_scale = scale
        save_settings(self.settings)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            theme.rescale(app, scale)
        self.status.set("info", t("qt.text.now", percent=scale))

    def apply_prefs(self, language: str, theme_name: str, *, save_to_profile: bool = True) -> None:
        self.settings.language = language
        self.settings.theme = theme_name
        save_settings(self.settings)
        if save_to_profile and self.current is not None:
            self.current = self.store.update(
                self.current.model_copy(update={"language": language, "theme": theme_name})
            )
        set_language(language)
        translate_qt(language)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            theme.apply(app, theme_name, self.settings.text_scale)
        self._rebuild()

    def profiles_changed(self, profile: Profile | None) -> None:
        if profile is not None:
            self._set_current(profile)
            self.settings.last_profile_id = profile.id
            save_settings(self.settings)
        elif self.current is not None:
            try:
                self._set_current(self.store.get(self.current.id))
            except ConfigError:
                self._set_current(self._initial_profile())
        else:
            self._set_current(self._initial_profile())
        self._rebuild()

    def open_wizard(self) -> None:
        ProfileDialog(
            self,
            self.store,
            require_test=True,
            intro=t("dialog.wizard_intro"),
            on_saved=self.profiles_changed,
        ).exec()

    def open_profiles(self, selected_id: str | None = None) -> None:
        """Menu -> Profiles: the only place where the active profile is changed."""
        ProfilesDialog(
            self,
            self.store,
            self.profiles_changed,
            active=lambda: self.current.id if self.current is not None else None,
            on_use=self.select_profile,
            selected_id=selected_id,
        ).exec()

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

        self._role_busy = True

        def done(report: ConnectionReport | None, err: BaseException | None) -> None:
            self._role_busy = False
            self.test_btn.setEnabled(True)
            if err is not None or report is None:
                kind, text = "danger", t("conn.err.server", detail=str(err))
            elif report.ok:
                kind, text = "ok", connection_text(report)
            else:
                kind, text = "danger", t(f"conn.err.{report.error_kind}", detail=report.message)
            self.status.set(kind, text)
            self.log_line(f"[{profile.name}] {text}")
            if report is not None and report.role is not None:
                if self.current is not None and self.current.id == profile.id:
                    self._role_checked = True
                self.apply_role(profile.id, report.role)

        run_in_background(
            self,
            lambda: check_connection(
                profile, lambda: secrets.require_password(profile.id), with_role=True
            ),
            done,
        )

    # -- role ----------------------------------------------------------------
    def detect_role(self) -> None:
        """Find the role of the current profile's account in the background (at start
        and at every profile switch); the profile follows what is found."""
        profile = self.current
        if profile is None or not secrets.has_password(profile.id):
            return  # not saved: found once the password is typed (_password_typed)
        self._role_busy = True
        self._role_checked = True

        def done(found: RoleReport | None, err: BaseException | None) -> None:
            self._role_busy = False
            if err is not None or found is None:
                self.log_line(f"[{profile.name}] " + t("role.detect_failed", detail=str(err)))
                return
            self.apply_role(profile.id, found)

        run_in_background(
            self, lambda: detect_role(profile, lambda: secrets.require_password(profile.id)), done
        )

    def _password_typed(self, profile_id: str) -> None:
        """A password that is not saved was just typed: find the role now, if nothing
        has found it yet this session (after the work that asked for it starts)."""
        if self.current is None or self.current.id != profile_id:
            return
        if self._role_busy or self._role_checked:
            return
        QTimer.singleShot(0, self.detect_role)

    def apply_role(self, profile_id: str, found: RoleReport) -> None:
        """Save a detected role in its profile; rebuild the pages when it changes them."""
        try:
            stored = self.store.get(profile_id)
        except ConfigError:
            return
        if not found.ok or found.role is None:
            why = t(f"conn.err.{found.error_kind}", detail=found.message)
            self.log_line(f"[{stored.name}] " + t("role.detect_failed", detail=why))
            return
        updated = self.store.update(
            stored.with_role(found.role.value, found.domains, found.all_domains)
        )
        if self.current is None or self.current.id != profile_id:
            return
        self.current = updated
        before = (stored.detected_role, stored.role_domains, stored.role_all_domains)
        if (updated.detected_role, updated.role_domains, updated.role_all_domains) != before:
            self.log_line(
                f"[{updated.name}] "
                + t(
                    "role.detected",
                    role=role_summary(
                        updated.detected_role,
                        None,
                        updated.role_domains,
                        all_domains=updated.role_all_domains,
                    ),
                )
            )
        if (stored.use_admin, stored.detected_role == "delegated", scope_of(stored)) != (
            updated.use_admin,
            updated.detected_role == "delegated",
            scope_of(updated),  # the pages say which domains they show
        ):
            self._rebuild()
        else:
            self._refresh_badges()


def create_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
        app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    settings = load_settings()
    theme.apply(app, settings.theme, settings.text_scale)
    return app


def smoke_test() -> int:
    """Build check of the packaged executable (``Diamante.exe --smoke-test``): start Qt,
    build the main window, import every module page, exit 0. No server is contacted."""
    import importlib

    from diamante.modules import load_builtin_modules

    app = create_app([sys.argv[0]])
    window = MainWindow(open_wizard=False)
    for module in load_builtin_modules():
        importlib.import_module(f"diamante.modules.{module.id}.qt")
    window.show()
    app.processEvents()
    window.close()
    return 0


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    install_log_redaction()
    if "--smoke-test" in sys.argv[1:]:
        sys.exit(smoke_test())
    app = create_app()
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
