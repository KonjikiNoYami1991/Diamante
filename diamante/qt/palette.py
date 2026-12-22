"""Command palette (Ctrl+K): type a few letters, press Enter to run a command."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.qt.dialogs import Dialog


@dataclass(frozen=True)
class Command:
    label: str
    run: Callable[[], None]
    group: str = ""  # shown before the label, e.g. "Open", "Profile"
    keywords: str = ""

    @property
    def text(self) -> str:
        return f"{self.group}: {self.label}" if self.group else self.label


def matches(command: Command, query: str) -> bool:
    """Every word of the query appears in the command (case-insensitive)."""
    haystack = f"{command.text} {command.keywords}".lower()
    return all(word in haystack for word in query.lower().split())


class CommandPalette(Dialog):
    def __init__(self, parent: QWidget | None, commands: list[Command]) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("qt.palette"))
        self.resize(560, 420)
        self.commands = commands
        self.chosen: Command | None = None
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setPlaceholderText(t("qt.palette_hint"))
        self.query.setAccessibleName(t("qt.palette"))
        self.query.textChanged.connect(self._filter)
        self.query.installEventFilter(self)
        layout.addWidget(self.query)
        self.list = QListWidget()
        self.list.setAccessibleName(t("qt.palette_results"))
        self.list.itemActivated.connect(self._run_item)
        layout.addWidget(self.list, 1)
        self._filter("")

    def _filter(self, text: str) -> None:
        self.list.clear()
        for command in self.commands:
            if matches(command, text):
                item = QListWidgetItem(command.text)
                item.setData(Qt.ItemDataRole.UserRole, command)
                self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def visible_texts(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())]

    def eventFilter(self, obj: object, event: object) -> bool:
        if (
            obj is self.query
            and isinstance(event, QKeyEvent)
            and event.type() == event.Type.KeyPress
        ):
            key = event.key()
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                row = self.list.currentRow() + (1 if key == Qt.Key.Key_Down else -1)
                if 0 <= row < self.list.count():
                    self.list.setCurrentRow(row)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                item = self.list.currentItem()
                if item is not None:
                    self._run_item(item)
                return True
        return super().eventFilter(obj, event)

    def _run_item(self, item: QListWidgetItem) -> None:
        self.chosen = item.data(Qt.ItemDataRole.UserRole)
        self.accept()


def open_palette(parent: QWidget | None, commands: list[Command], text: str = "") -> Command | None:
    """Show the palette; run and return the chosen command (None if cancelled)."""
    dialog = CommandPalette(parent, commands)
    if text:
        dialog.query.setText(text)
    if dialog.exec() == QDialog.DialogCode.Accepted and dialog.chosen is not None:
        dialog.chosen.run()
        return dialog.chosen
    return None
