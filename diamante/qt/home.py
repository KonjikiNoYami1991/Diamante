"""Overview page: status tiles (server, services, queues, quotas), quick actions,
favourites, recently used objects and the activity log.

The tiles are filled by the same read-only checks as the Health page (one login), only
for admin profiles with the Health module enabled, when the user asks or when the
window is first shown.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.modules.health.checks import CHECKS, CheckResult, Status, run_dashboard
from diamante.qt import icons, theme
from diamante.qt.outline import LogView
from diamante.qt.page import STATUS_KIND
from diamante.qt.widgets import Badge, StatusLabel, muted
from diamante.qt.worker import run_in_background

QUICK_COLUMNS = 3

TILE_PAGE = {"health": "health", "services": "health", "queue": "queue", "quota": "health"}


def tile_summary(check: str, result: CheckResult) -> str:
    """One short line for a tile, from the check's details (localized)."""
    details = result.details
    if result.status is Status.UNKNOWN and not details:
        return result.summary
    if check == "health":
        return t("health.healthy") if details.get("healthy") else t("health.unhealthy")
    if check == "services":
        services = details.get("services", [])
        down = sum(1 for s in services if not s["running"])
        return t("health.services_summary", down=down, total=len(services))
    if check == "queue":
        total = sum(s.get("total", 0) for s in details.get("servers", []) if not s.get("error"))
        return t("queue.total", total=total)
    if check == "quota":
        accounts = details.get("accounts", [])
        top = accounts[0] if accounts else None
        return (
            t("qt.home.quota_top", name=top["name"], percent=f"{top['percent']:.0f}")
            if top
            else "—"
        )
    return result.summary


class Tile(QFrame):
    def __init__(self, check: str, open_page: Callable[[str], Any]) -> None:
        super().__init__()
        self.check = check
        self.setObjectName("tile")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 8, 12, 6)
        box.setSpacing(2)
        head = QHBoxLayout()
        self.title = QLabel(f"<b>{t(f'health.section.{check}')}</b>")
        head.addWidget(self.title)
        head.addStretch(1)
        self.badge_box = QHBoxLayout()
        head.addLayout(self.badge_box)
        box.addLayout(head)
        self.text = QLabel(t("qt.home.not_loaded"))
        self.text.setWordWrap(True)
        foot = QHBoxLayout()
        foot.addWidget(self.text, 1)
        box.addLayout(foot, 1)
        self.open_btn = QPushButton(t("qt.home.open"))
        self.open_btn.setProperty("role", "link")
        self.open_btn.setAccessibleName(t("qt.home.open") + " " + t(f"health.section.{check}"))
        # The detail page if it is enabled, otherwise Health (which shows every check).
        self.open_btn.clicked.connect(
            lambda _c=False: open_page(TILE_PAGE[check]) or open_page("health")
        )
        foot.addWidget(self.open_btn, 0, Qt.AlignmentFlag.AlignBottom)
        self.badge: Badge | None = None

    def show_result(self, result: CheckResult) -> None:
        if self.badge is not None:
            self.badge.deleteLater()
        kind = STATUS_KIND[result.status.name] if result.status is not Status.UNKNOWN else "warning"
        self.badge = Badge(kind, t("health.status." + result.status.name))
        self.badge_box.addWidget(self.badge)
        self.text.setText(tile_summary(self.check, result))
        self.setAccessibleDescription(f"{self.badge.text()} — {self.text.text()}")

    def badge_text(self) -> str:
        return self.badge.text() if self.badge is not None else ""


class TaskCard(QPushButton):
    """A big "start here" button: a picture, what it does, one line on how."""

    def __init__(self, icon_name: str, title: str, text: str, run: Callable[[], Any]) -> None:
        super().__init__()
        self.setObjectName("taskCard")
        self.title_text = title
        self.setAccessibleName(title)
        self.setAccessibleDescription(text)
        self.setToolTip(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 12, 10)
        row.setSpacing(12)
        picture = QLabel()
        picture.setPixmap(icons.pixmap(icon_name, theme.current().highlight, 28))
        picture.setFixedSize(30, 30)
        row.addWidget(picture, 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(2)
        name = QLabel(title)
        name.setObjectName("taskTitle")
        font = name.font()
        font.setBold(True)
        name.setFont(font)
        words.addWidget(name)
        detail = muted(text)
        words.addWidget(detail)
        row.addLayout(words, 1)
        for label in (picture, name, detail):  # the click belongs to the button
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedHeight(76)
        self.clicked.connect(lambda _c=False: run())


def panel(title: str, *head: QWidget) -> tuple[QFrame, QVBoxLayout, QLabel]:
    """A white rounded box with a title line (and small buttons on its right)."""
    frame = QFrame()
    frame.setObjectName("panel")
    box = QVBoxLayout(frame)
    box.setContentsMargins(14, 10, 14, 12)
    label = QLabel(title)
    label.setProperty("role", "heading")
    row = QHBoxLayout()
    row.addWidget(label)
    row.addStretch(1)
    for widget in head:
        row.addWidget(widget)
    box.addLayout(row)
    return frame, box, label


class HomePage(QWidget):
    # (id, icon, the page it needs, what it runs on the window)
    TASKS = (
        ("find", "search", None),
        ("compare", "compare", "compare"),
        ("duplicate", "copy", "accounts"),
        ("onboarding", "person_add", "onboarding"),
        ("whohas", "key", "whohas"),
        ("reverse", "eye", "reverse"),
        ("logins", "lock", "logins"),
        ("bulk", "layers", "bulk"),
    )
    TASK_COLUMNS = 4

    def __init__(self, window: Any) -> None:
        super().__init__()
        self.window_ = window
        self.busy = False
        self.loaded_once = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        root = QVBoxLayout(inner)
        root.setContentsMargins(4, 4, 14, 8)
        root.setSpacing(10)
        hero = QLabel(t("qt.home.hero"))
        hero.setProperty("role", "hero")
        root.addWidget(hero)
        root.addWidget(muted(t("qt.home.hero_hint")))

        self.tasks = QGridLayout()
        self.tasks.setSpacing(10)
        root.addLayout(self.tasks)
        self.task_cards: list[TaskCard] = []

        state, state_box, _label = panel(t("qt.home.state"))
        head = state_box.itemAt(0).layout()
        self.updated = muted("")
        self.updated.setWordWrap(False)
        head.addWidget(self.updated)
        self.refresh_btn = QPushButton(t("health.refresh"))
        self.refresh_btn.clicked.connect(lambda _c=False: self.refresh())
        head.addWidget(self.refresh_btn)
        self.tiles: dict[str, Tile] = {}
        grid = QGridLayout()
        grid.setSpacing(10)
        for i, check in enumerate(CHECKS):
            tile = Tile(check, window.show_page)
            self.tiles[check] = tile
            grid.addWidget(tile, 0, i)
        self.tiles_note = StatusLabel()
        self.tiles_note.setVisible(False)  # takes room only while it says something
        state_box.addLayout(grid)
        state_box.addWidget(self.tiles_note)
        root.addWidget(state)

        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        actions, actions_box, _label = panel(t("qt.home.quick"))
        self.quick = QGridLayout()  # wraps: labels are never cut, however many modules
        self.quick.setHorizontalSpacing(6)
        self.quick.setVerticalSpacing(0)
        for column in range(1, QUICK_COLUMNS + 1):  # column 0: the group's name
            self.quick.setColumnStretch(column, 1)
        actions_box.addLayout(self.quick)
        actions_box.addStretch(1)
        bottom.addWidget(actions, 5)

        side = QVBoxLayout()
        side.setSpacing(10)
        for attr, key in (("recent_list", "qt.recent"), ("fav_list", "qt.favourites")):
            extra = []
            if attr == "recent_list":
                self.clear_recent_btn = self._clear_button("qt.clear_recent")
                extra.append(self.clear_recent_btn)
            frame, box, label = panel(t(key), *extra)
            widget = QListWidget()
            widget.setObjectName("plain")
            widget.setAccessibleName(t(key))
            widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            widget.setMinimumHeight(64)
            label.setBuddy(widget)
            box.addWidget(widget)
            side.addWidget(frame, 3 if attr == "recent_list" else 2)
            setattr(self, attr, widget)
        self.clear_log_btn = self._clear_button("qt.clear_log")
        frame, box, log_label = panel(t("qt.activity"), self.clear_log_btn)
        self.log_box = LogView()
        self.log_box.setAccessibleName(t("qt.activity"))
        self.log_box.setMinimumHeight(64)
        log_label.setBuddy(self.log_box)
        box.addWidget(self.log_box)
        side.addWidget(frame, 2)
        bottom.addLayout(side, 3)
        root.addLayout(bottom, 1)
        self.update_availability()

    def set_tasks(self) -> None:
        """The "start here" cards: one per thing an administrator comes to do, only
        for the pages this profile has."""
        window = self.window_
        while self.tasks.count():
            item = self.tasks.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.task_cards = []
        pages = getattr(window, "pages", {})
        runs: dict[str, Callable[[], Any]] = {
            "find": window.focus_search,
            "duplicate": lambda: window.duplicate_object("account"),
        }
        for task, icon_name, needs in self.TASKS:
            if needs is not None and needs not in pages:
                continue
            if task == "duplicate" and not window.can_duplicate("account"):
                continue
            run = runs.get(task, lambda page=needs: window.show_page(page))
            card = TaskCard(icon_name, t(f"qt.home.task.{task}"), t(f"qt.home.task.{task}.d"), run)
            index = len(self.task_cards)
            self.tasks.addWidget(card, index // self.TASK_COLUMNS, index % self.TASK_COLUMNS)
            self.task_cards.append(card)
        for column in range(self.TASK_COLUMNS):
            self.tasks.setColumnStretch(column, 1)

    def task_titles(self) -> list[str]:
        return [card.title_text for card in self.task_cards]

    def _note(self, kind: str, text: str) -> None:
        self.tiles_note.set(kind, text)
        self.tiles_note.setVisible(bool(text))

    @staticmethod
    def _clear_button(name_key: str) -> QPushButton:
        """A short "Clear" button; its accessible name and tooltip say what it clears."""
        button = QPushButton(t("qt.clear_short"))
        button.setAccessibleName(t(name_key))
        button.setToolTip(t(name_key))
        return button

    # -- tiles ---------------------------------------------------------------------
    def available(self) -> bool:
        profile = self.window_.current
        return bool(
            profile is not None
            and profile.use_admin
            and profile.detected_role != "delegated"
            and "health" in [m.id for m in self.window_.modules()]
        )

    def update_availability(self) -> None:
        ok = self.available()
        self.refresh_btn.setEnabled(ok)
        if not ok:
            profile = self.window_.current
            delegated = profile is not None and profile.detected_role == "delegated"
            self._note("info", t("role.global_only" if delegated else "qt.home.tiles_need_admin"))
        for tile in self.tiles.values():
            tile.setEnabled(ok)

    def refresh(self) -> None:
        profile = self.window_.current
        if self.busy or not self.available() or profile is None:
            return
        try:
            password = secrets.require_password(profile.id)  # GUI thread
        except DiamanteError as exc:
            self._note("danger", str(exc))
            return
        self.busy = True
        self.loaded_once = True
        self.refresh_btn.setEnabled(False)
        self._note("busy", t("health.loading"))
        run_in_background(self, lambda: run_dashboard(profile, lambda: password), self.done)

    def done(self, results: dict[str, CheckResult] | None, error: BaseException | None) -> None:
        self.busy = False
        self.refresh_btn.setEnabled(True)
        if error is not None or results is None:
            self._note("danger", t("qt.failed", detail=str(redact(str(error)))))
            return
        self.show_results(results)

    def show_results(self, results: dict[str, CheckResult]) -> None:
        for check, result in results.items():
            if check in self.tiles:
                self.tiles[check].show_result(result)
        self._note("", "")
        self.updated.setText(t("health.updated_at", time=datetime.now().strftime("%H:%M:%S")))

    # -- quick actions -----------------------------------------------------------
    def set_quick_actions(
        self, actions: list[tuple[str, Callable[[], None]]], groups: list[str] | None = None
    ) -> None:
        """One row per sidebar group: the group's name, then its buttons (wrapping)."""
        while self.quick.count():
            item = self.quick.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        if not actions:
            self.quick.addWidget(muted(t("qt.empty_list")), 0, 0)
            return
        groups = groups if groups and len(groups) == len(actions) else [""] * len(actions)
        row, column, current = -1, QUICK_COLUMNS, None
        for (label, slot), group in zip(actions, groups, strict=True):
            if group != current or column == QUICK_COLUMNS:
                row, column = row + 1, 0
                if group != current:
                    current = group
                    if group:
                        name = muted(t(f"qt.group.{group}"))
                        font = name.font()
                        font.setBold(True)
                        name.setFont(font)
                        name.setWordWrap(False)
                        name.setAlignment(Qt.AlignmentFlag.AlignVCenter)
                        self.quick.addWidget(name, row, 0)
            button = QPushButton(label)
            button.setProperty("role", "link")
            button.setToolTip(label)
            button.clicked.connect(lambda _c=False, s=slot: s())
            self.quick.addWidget(button, row, column + 1)
            column += 1

    def quick_labels(self) -> list[str]:
        out = []
        for i in range(self.quick.count()):
            widget = self.quick.itemAt(i).widget()
            if isinstance(widget, QPushButton):
                out.append(widget.text())
        return out
