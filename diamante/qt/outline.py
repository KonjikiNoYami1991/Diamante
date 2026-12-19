"""Organised read-only views that replace plain text boxes.

- ``OutlineView``: lines shown as a tree (indented lines become children of the line
  above), with problem lines marked by icon, words and colour. Same small API as
  ``ReadOnlyText`` (``set_lines``, ``clear``, ``toPlainText``, ``textChanged``,
  placeholder) so pages can swap one for the other.
- ``DataTable``: rows and columns with a header, read-only, sortable, copyable.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHeaderView,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from diamante.core.i18n import t
from diamante.qt import theme
from diamante.qt.widgets import ICONS

# A line, or a line with its kind ("ok", "warning", "danger", "info", "muted").
Line = str | tuple[str, str | None]

_STEP = re.compile(r"^\d+\. ")


def brush(kind: str) -> QBrush:
    """Text colour for a kind, from the current theme (WCAG AA tested pairs)."""
    p = theme.current()
    colour = {
        "ok": p.ok_text,
        "warning": p.warning_text,
        "danger": p.danger_text,
        "muted": p.muted,
    }.get(kind, p.text)
    return QBrush(QColor(colour))


def _split(line: Line) -> tuple[str, str | None]:
    return (line, None) if isinstance(line, str) else (line[0], line[1])


class _Placeholder:
    """Paints a muted hint on an empty view (QTreeWidget has no placeholder)."""

    placeholder = ""

    def setPlaceholderText(self, text: str) -> None:
        self.placeholder = text
        self.viewport().update()  # type: ignore[attr-defined]

    def placeholderText(self) -> str:
        return self.placeholder

    def _paint_placeholder(self) -> None:
        if not self.placeholder or self.topLevelItemCount():  # type: ignore[attr-defined]
            return
        viewport = self.viewport()  # type: ignore[attr-defined]
        painter = QPainter(viewport)
        painter.setPen(QColor(theme.current().muted))
        rect = viewport.rect().adjusted(8, 6, -8, -6)
        flags = Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap
        painter.drawText(rect, int(flags), self.placeholder)
        painter.end()


class OutlineView(_Placeholder, QTreeWidget):
    """Lines as an expanded tree; Ctrl+C copies the selection (or everything)."""

    textChanged = Signal()

    def __init__(self, parent: QWidget | None = None, *, wrap: bool = True) -> None:
        super().__init__(parent)
        self.setColumnCount(1)
        self.setHeaderHidden(True)
        self.setWordWrap(wrap)
        self.setUniformRowHeights(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.header().setStretchLastSection(True)
        self._lines: list[str] = []
        QShortcut(QKeySequence.StandardKey.Copy, self, activated=self.copy)

    # -- ReadOnlyText-compatible API
    def set_lines(self, lines: Iterable[Line]) -> None:
        self.clear(emit=False)
        parents: list[tuple[int, QTreeWidgetItem]] = []  # (indent, item)
        for raw in lines:
            text, kind = _split(raw)
            self._lines.append(text)
            stripped = text.strip()
            if not stripped:
                parents = []  # a blank line closes the current group
                continue
            indent = len(text) - len(text.lstrip(" "))
            while parents and parents[-1][0] >= indent:
                parents.pop()
            shown = f"{ICONS[kind]} {stripped}" if kind in ICONS else stripped
            item = QTreeWidgetItem([shown])
            item.setToolTip(0, stripped)
            if kind:
                item.setForeground(0, brush(kind))
            if parents:
                parents[-1][1].addChild(item)
            else:
                self.addTopLevelItem(item)
            parents.append((indent, item))
        self._finish()

    def append_line(self, line: Line) -> None:
        self.set_lines([*self._lines, line])

    def clear(self, emit: bool = True) -> None:  # type: ignore[override]
        super().clear()
        self._lines = []
        if emit:
            self.textChanged.emit()
            self.viewport().update()

    def toPlainText(self) -> str:
        return "\n".join(self._lines)

    # -- internals
    def _finish(self) -> None:
        self.expandAll()
        # Parents (titles, steps with details) in bold: the structure reads at a glance.
        for i in range(self.topLevelItemCount()):
            self._bold_parents(self.topLevelItem(i))
        self.textChanged.emit()
        self.viewport().update()

    def _bold_parents(self, item: QTreeWidgetItem) -> None:
        is_title = item.parent() is None and _STEP.match(item.toolTip(0)) is None
        if item.childCount() or is_title:
            font = QFont(item.font(0))
            font.setBold(True)
            item.setFont(0, font)
        for i in range(item.childCount()):
            self._bold_parents(item.child(i))

    def copy(self) -> None:
        items = self.selectedItems()
        if not items:
            QApplication.clipboard().setText(self.toPlainText())
            return
        out = []
        for item in items:
            depth, p = 0, item.parent()
            while p is not None:
                depth, p = depth + 1, p.parent()
            out.append("  " * depth + item.toolTip(0))
        QApplication.clipboard().setText("\n".join(out))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._paint_placeholder()


class DataTable(_Placeholder, QTreeWidget):
    """A read-only table: header, rows, optional mark per row (always with words)."""

    def __init__(self, headers: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setRootIsDecorated(False)
        self.setHeaderLabels(list(headers))
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSortingEnabled(True)
        self.setAlternatingRowColors(True)
        self.header().setStretchLastSection(True)
        QShortcut(QKeySequence.StandardKey.Copy, self, activated=self.copy)

    def set_headers(self, headers: Sequence[str]) -> None:
        self.setColumnCount(len(headers))
        self.setHeaderLabels(list(headers))

    def set_rows(self, rows: Iterable[Sequence[object] | tuple[Sequence[object], str | None]]):
        """Each row: values, or (values, kind) where kind marks a problem row."""
        self.setSortingEnabled(False)
        self.clear()
        for row in rows:
            if isinstance(row, tuple) and len(row) == 2 and not isinstance(row[0], str):
                values, kind = row  # type: ignore[misc]
            else:
                values, kind = row, None
            item = QTreeWidgetItem(["" if v is None else str(v) for v in values])
            for c in range(item.columnCount()):
                if values and isinstance(values[c], int | float):
                    item.setTextAlignment(c, Qt.AlignmentFlag.AlignRight)
                if kind:
                    item.setForeground(c, brush(kind))
            self.addTopLevelItem(item)
        for c in range(self.columnCount()):
            self.resizeColumnToContents(c)
        self.setSortingEnabled(False)  # keep the order given (worst first)
        self.viewport().update()

    def rows_text(self) -> list[list[str]]:
        return [
            [self.topLevelItem(r).text(c) for c in range(self.columnCount())]
            for r in range(self.topLevelItemCount())
        ]

    def toPlainText(self) -> str:
        head = [self.headerItem().text(c) for c in range(self.columnCount())]
        return "\n".join("\t".join(r) for r in [head, *self.rows_text()])

    def copy(self) -> None:
        items = self.selectedItems() or [
            self.topLevelItem(r) for r in range(self.topLevelItemCount())
        ]
        cols = range(self.columnCount())
        QApplication.clipboard().setText(
            "\n".join("\t".join(i.text(c) for c in cols) for i in items)
        )

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._paint_placeholder()


class LogView(_Placeholder, QTreeWidget):
    """An activity log as a list: time, then the event; the newest row stays in view."""

    def __init__(self, parent: QWidget | None = None, *, max_rows: int = 500) -> None:
        super().__init__(parent)
        self.max_rows = max_rows
        self.setRootIsDecorated(False)
        self.setHeaderLabels([t("qt.log.time"), t("qt.log.event")])
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setWordWrap(True)
        self.setUniformRowHeights(False)
        self.header().setStretchLastSection(True)
        self._lines: list[str] = []
        QShortcut(QKeySequence.StandardKey.Copy, self, activated=self.copy)

    def append_line(self, line: str, when: str | None = None) -> None:
        stamp = datetime.now().strftime("%H:%M:%S") if when is None else when
        item = QTreeWidgetItem([stamp, line])
        item.setToolTip(1, line)
        self.addTopLevelItem(item)
        self._lines.append(line)
        while self.topLevelItemCount() > self.max_rows:
            self.takeTopLevelItem(0)
            self._lines.pop(0)
        if self.columnWidth(0) < 10:
            self.resizeColumnToContents(0)
        self.scrollToItem(item)

    def set_lines(self, lines: Iterable[str]) -> None:
        self.set_rows(("", line) for line in lines)

    def set_rows(self, rows: Iterable[tuple[str, str]]) -> None:
        """Rows already timed (e.g. the log kept while the window is rebuilt)."""
        self.clear()
        for when, line in rows:
            self.append_line(line, when)

    def clear(self) -> None:  # type: ignore[override]
        super().clear()
        self._lines = []
        self.viewport().update()

    def toPlainText(self) -> str:
        return "\n".join(self._lines)

    def copy(self) -> None:
        items = self.selectedItems() or [
            self.topLevelItem(r) for r in range(self.topLevelItemCount())
        ]
        QApplication.clipboard().setText(
            "\n".join(f"{i.text(0)} {i.text(1)}".strip() for i in items)
        )

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._paint_placeholder()
