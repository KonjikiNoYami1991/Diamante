"""Base of a module page in the Qt interface, and small helpers shared by pages."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.writes import PlannedChange
from diamante.qt import confirm
from diamante.qt.widgets import StatusLabel, title_label
from diamante.qt.worker import run_in_background

STATUS_KIND = {"OK": "ok", "WARNING": "warning", "CRITICAL": "danger", "UNKNOWN": "info"}


class ModulePage(QWidget):
    """``app`` is the main window (``current``, ``store``, ``log_line``, ``remember``...)."""

    def __init__(self, app: Any, title_key: str) -> None:
        super().__init__()
        self.app = app
        self.profile: Profile | None = getattr(app, "current", None)
        self.busy = False
        self._busy_widgets: list[QWidget] = []
        self.root = QVBoxLayout(self)
        self.root.addWidget(title_label(t(title_key)))
        self.status = StatusLabel()
        self._client: SoapClient | None = None
        self.dry_run: QCheckBox | None = None

    # -- helpers -----------------------------------------------------------------
    def button(self, key: str, slot: Callable[[], Any], *, busy: bool = True) -> QPushButton:
        btn = QPushButton(t(key))
        btn.clicked.connect(lambda _checked=False: slot())
        if busy:
            self._busy_widgets.append(btn)
        return btn

    def row(self, *widgets: QWidget | None, stretch: bool = True) -> QHBoxLayout:
        box = QHBoxLayout()
        for w in widgets:
            if w is not None:
                box.addWidget(w)
        if stretch:
            box.addStretch(1)
        return box

    def set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        for w in self._busy_widgets:
            w.setEnabled(not busy)
        if busy:
            self.status.set("busy", text or t("qt.working"))

    def password(self) -> Callable[[], str]:
        """Read the password now (GUI thread); the worker gets a closure."""
        assert self.profile is not None
        value = secrets.require_password(self.profile.id)
        return lambda: value

    def start(
        self,
        work: Callable[[], Any],
        done: Callable[[Any], None],
        *,
        text: str = "",
        failed_key: str = "qt.failed",
    ) -> bool:
        """Run ``work`` in the background; ``done(result)`` on success, an error otherwise."""
        if self.busy:
            return False
        self.set_busy(True, text)

        def finished(result: Any, error: BaseException | None) -> None:
            self.set_busy(False)
            if error is not None:
                self.status.set("danger", t(failed_key, detail=str(redact(str(error)))))
                return
            self.status.clear_status()
            done(result)

        run_in_background(self, work, finished)
        return True

    def guard(self, fn: Callable[[], Any]) -> Any:
        """Run ``fn`` on the GUI thread, turning known errors into a status line."""
        try:
            return fn()
        except (ValueError, DiamanteError) as exc:
            self.status.set("danger", str(redact(str(exc))))
            return None

    # -- server session --------------------------------------------------------
    def client(self) -> SoapClient:
        """Called only from the worker (one at a time): one login reused by the page."""
        if self._client is None:
            profile = self.profile
            assert profile is not None
            client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            client.login()
            self._client = client
        return self._client

    def drop_client(self) -> None:
        """After an error the next operation logs in again."""
        self._client = None

    # -- write mode --------------------------------------------------------------
    @property
    def writable(self) -> bool:
        return bool(self.profile and self.profile.write_mode_enabled)

    def make_dry_run(self) -> QCheckBox:
        """Dry-run switch: forced on (and disabled) when the profile is read-only."""
        box = QCheckBox(t("write.dry_run"))
        box.setChecked(not self.writable)
        box.setEnabled(self.writable)
        self.dry_run = box
        return box

    def is_dry_run(self) -> bool:
        return not self.writable or self.dry_run is None or self.dry_run.isChecked()

    def read_only_hint(self, key: str) -> QWidget | None:
        if self.writable:
            return None
        hint = StatusLabel()
        hint.set("warning", t(key))
        return hint

    def danger(self, btn: QPushButton) -> QPushButton:
        btn.setProperty("role", "danger")
        return btn

    def confirm_and_run(
        self,
        change: PlannedChange,
        work: Callable[[bool], Any],
        done: Callable[[Any, bool], None] | None = None,
    ) -> bool:
        """Confirmation dialog, then ``work(dry_run)`` in the background.

        ``done(result, dry_run)`` runs on success; the default shows the write result
        (``write.result.*``) and logs it.
        """
        if self.busy or self.profile is None:
            return False
        dry_run = self.is_dry_run()
        if not confirm.ask_confirmation(self, change, dry_run=dry_run):
            return False
        profile = self.profile

        def finished(result: Any) -> None:
            self.log(f"[{profile.name}] {change.summary}: {result}")
            if done is not None:
                done(result, dry_run)
            elif isinstance(result, str):
                self.status.set("ok", t(f"write.result.{result}"))

        def failed_safe() -> Any:
            try:
                return work(dry_run)
            except Exception:
                self._client = None
                raise

        return self.start(failed_safe, finished, text=t("qt.working"))

    def log(self, line: str) -> None:
        if hasattr(self.app, "log_line"):
            self.app.log_line(line)


def make_tree(headers: list[str], *, multi: bool = False) -> QTreeWidget:
    tree = QTreeWidget()
    tree.setHeaderLabels(headers)
    tree.setAlternatingRowColors(True)
    tree.setRootIsDecorated(False)
    tree.setUniformRowHeights(True)
    tree.setSelectionMode(
        QAbstractItemView.SelectionMode.ExtendedSelection
        if multi
        else QAbstractItemView.SelectionMode.SingleSelection
    )
    tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    tree.header().setStretchLastSection(True)
    return tree


def tree_item(values: Iterable[object], data: object = None) -> QTreeWidgetItem:
    item = QTreeWidgetItem([str(v) for v in values])
    if data is not None:
        item.setData(0, Qt.ItemDataRole.UserRole, data)
    return item


def item_data(item: QTreeWidgetItem | None) -> Any:
    return None if item is None else item.data(0, Qt.ItemDataRole.UserRole)


def copy_selection(tree: QTreeWidget) -> str:
    lines = [
        "\t".join(item.text(c) for c in range(tree.columnCount())) for item in tree.selectedItems()
    ]
    text = "\n".join(lines)
    if text:
        QApplication.clipboard().setText(text)
    return text


def fit_columns(tree: QTreeWidget, max_width: int = 420) -> None:
    for c in range(tree.columnCount()):
        tree.resizeColumnToContents(c)
        if tree.columnWidth(c) > max_width:
            tree.setColumnWidth(c, max_width)
