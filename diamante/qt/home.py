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
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from diamante import TAGLINE
from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t, tr
from diamante.core.redact import redact
from diamante.modules.health.checks import CHECKS, CheckResult, Status, run_dashboard
from diamante.qt.outline import LogView
from diamante.qt.page import STATUS_KIND
from diamante.qt.widgets import Badge, StatusLabel, muted, title_label
from diamante.qt.worker import run_in_background

QUICK_COLUMNS = 4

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
        head = QHBoxLayout()
        self.title = QLabel(f"<b>{t(f'health.section.{check}')}</b>")
        head.addWidget(self.title)
        head.addStretch(1)
        self.badge_box = QHBoxLayout()
        head.addLayout(self.badge_box)
        box.addLayout(head)
        self.text = QLabel(t("qt.home.not_loaded"))
        self.text.setWordWrap(True)
        box.addWidget(self.text, 1)
        self.open_btn = QPushButton(t("qt.home.open"))
        self.open_btn.setAccessibleName(t("qt.home.open") + " " + t(f"health.section.{check}"))
        # The detail page if it is enabled, otherwise Health (which shows every check).
        self.open_btn.clicked.connect(
            lambda _c=False: open_page(TILE_PAGE[check]) or open_page("health")
        )
        box.addWidget(self.open_btn, 0, Qt.AlignmentFlag.AlignLeft)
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


class HomePage(QWidget):
    def __init__(self, window: Any) -> None:
        super().__init__()
        self.window_ = window
        self.busy = False
        self.loaded_once = False
        root = QVBoxLayout(self)
        head = QHBoxLayout()
        head.addWidget(title_label(t("qt.home.title")))
        head.addStretch(1)
        self.updated = QLabel("")
        head.addWidget(self.updated)
        self.refresh_btn = QPushButton(t("health.refresh"))
        self.refresh_btn.clicked.connect(lambda _c=False: self.refresh())
        head.addWidget(self.refresh_btn)
        root.addLayout(head)
        root.addWidget(muted(f"{tr(TAGLINE)} — {t('qt.welcome')}"))

        self.tiles: dict[str, Tile] = {}
        grid = QGridLayout()
        for i, check in enumerate(CHECKS):
            tile = Tile(check, window.show_page)
            self.tiles[check] = tile
            grid.addWidget(tile, 0, i)
        self.tiles_note = StatusLabel()
        root.addLayout(grid)
        root.addWidget(self.tiles_note)

        root.addWidget(QLabel(f"<b>{t('qt.home.quick')}</b>"))
        self.quick = QGridLayout()  # wraps: labels are never cut, however many modules
        for column in range(1, QUICK_COLUMNS + 1):  # column 0: the group's name
            self.quick.setColumnStretch(column, 1)
        root.addLayout(self.quick)

        split = QSplitter(Qt.Orientation.Horizontal)
        for attr, key in (("fav_list", "qt.favourites"), ("recent_list", "qt.recent")):
            holder = QWidget()
            box = QVBoxLayout(holder)
            box.setContentsMargins(0, 0, 0, 0)
            label = QLabel(f"<b>{t(key)}</b>")
            widget = QListWidget()
            widget.setAccessibleName(t(key))
            widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            label.setBuddy(widget)
            head_row = QHBoxLayout()
            head_row.addWidget(label)
            head_row.addStretch(1)
            if attr == "recent_list":
                self.clear_recent_btn = self._clear_button("qt.clear_recent")
                head_row.addWidget(self.clear_recent_btn)
            box.addLayout(head_row)
            box.addWidget(widget)
            split.addWidget(holder)
            setattr(self, attr, widget)
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        log_label = QLabel(f"<b>{t('qt.activity')}</b>")
        self.log_box = LogView()
        self.log_box.setAccessibleName(t("qt.activity"))
        log_label.setBuddy(self.log_box)
        head_row = QHBoxLayout()
        head_row.addWidget(log_label)
        head_row.addStretch(1)
        self.clear_log_btn = self._clear_button("qt.clear_log")
        head_row.addWidget(self.clear_log_btn)
        box.addLayout(head_row)
        box.addWidget(self.log_box)
        split.addWidget(holder)
        split.setSizes([260, 260, 420])
        row_height = self.clear_log_btn.sizeHint().height()  # the three titles on one line
        for label in split.findChildren(QLabel):
            label.setMinimumHeight(row_height)
        root.addWidget(split, 1)
        self.update_availability()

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
            self.tiles_note.set(
                "info", t("role.global_only" if delegated else "qt.home.tiles_need_admin")
            )
        for tile in self.tiles.values():
            tile.setEnabled(ok)

    def refresh(self) -> None:
        profile = self.window_.current
        if self.busy or not self.available() or profile is None:
            return
        try:
            password = secrets.require_password(profile.id)  # GUI thread
        except DiamanteError as exc:
            self.tiles_note.set("danger", str(exc))
            return
        self.busy = True
        self.loaded_once = True
        self.refresh_btn.setEnabled(False)
        self.tiles_note.set("busy", t("health.loading"))
        run_in_background(self, lambda: run_dashboard(profile, lambda: password), self.done)

    def done(self, results: dict[str, CheckResult] | None, error: BaseException | None) -> None:
        self.busy = False
        self.refresh_btn.setEnabled(True)
        if error is not None or results is None:
            self.tiles_note.set("danger", t("qt.failed", detail=str(redact(str(error)))))
            return
        self.show_results(results)

    def show_results(self, results: dict[str, CheckResult]) -> None:
        for check, result in results.items():
            if check in self.tiles:
                self.tiles[check].show_result(result)
        self.tiles_note.clear_status()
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
                        name.setAlignment(Qt.AlignmentFlag.AlignVCenter)
                        self.quick.addWidget(name, row, 0)
            button = QPushButton(label)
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
