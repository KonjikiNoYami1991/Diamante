"""Small shared widgets: status with icon + words, badges, read-only text, messages."""

from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QFormLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QSizePolicy,
    QWidget,
)

from diamante.core.i18n import t

# Status is always said with a symbol and words, never with colour alone.
ICONS = {"ok": "✔", "warning": "⚠", "danger": "✖", "info": "ⓘ", "busy": "…"}


def _restyle(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


class StatusLabel(QLabel):
    """A line of status: ``set("ok", "Connected")`` shows "✔ Connected" in the ok colour."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.kind = ""
        self.setAccessibleName(t("qt.status"))

    def set(self, kind: str, text: str) -> None:
        self.kind = kind
        icon = ICONS.get(kind, "")
        self.setText(f"{icon} {text}".strip() if text else "")
        self.setProperty("role", kind if kind in ("ok", "warning", "danger") else "")
        self.setAccessibleDescription(text)
        _restyle(self)
        if text and kind in ("ok", "warning", "danger"):
            announce(self, text)

    def clear_status(self) -> None:
        self.set("", "")


def announce(widget: QWidget, text: str) -> None:
    """Have screen readers say ``text`` now (results and errors appear in a status
    line the reader would not otherwise notice). Qt 6.8+; nothing on older Qt or when
    no assistive technology is listening."""
    from PySide6 import QtGui

    event_type = getattr(QtGui, "QAccessibleAnnouncementEvent", None)
    if event_type is None or not QtGui.QAccessible.isActive():
        return
    QtGui.QAccessible.updateAccessibility(event_type(widget, text))


class Badge(QLabel):
    def __init__(self, kind: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(f"{ICONS.get(kind, '')} {text}".strip(), parent)
        self.setProperty("badge", kind)
        self.setAccessibleName(text)
        # Bold in code too (the style sheet's bold is not in the size hint), and never let
        # the search box squeeze the badge: a cut badge would hide its words.
        font = self.font()
        font.setBold(True)
        self.setFont(font)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)


class ReadOnlyText(QPlainTextEdit):
    """Monospaced, selectable, read-only text (plans, logs, results)."""

    def __init__(
        self, parent: QWidget | None = None, *, wrap: bool = False, prose: bool = False
    ) -> None:
        """``prose``: sentences, not columns of data: the normal font, not monospaced."""
        super().__init__(parent)
        self.setReadOnly(True)
        if not prose:
            self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth if wrap else QPlainTextEdit.LineWrapMode.NoWrap
        )

    def set_lines(self, lines: list[str]) -> None:
        self.setPlainText("\n".join(lines))

    def append_line(self, line: str) -> None:
        self.appendPlainText(line)


def add_row(form: QFormLayout, label: str, widget: QWidget) -> QLabel:
    """A labelled row whose label is the widget's buddy and accessible name."""
    lab = QLabel(label)
    lab.setBuddy(widget)
    widget.setAccessibleName(label.rstrip(":"))
    form.addRow(lab, widget)
    return lab


def title_label(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setProperty("role", "title")
    return lab


def muted(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setProperty("role", "muted")
    lab.setWordWrap(True)
    return lab


def bold(widget: QWidget) -> QWidget:
    font = QFont(widget.font())
    font.setBold(True)
    widget.setFont(font)
    return widget


def error(parent: QWidget | None, text: str) -> None:
    QMessageBox.critical(parent, t("dialog.error"), text)


def info(parent: QWidget | None, title: str, text: str) -> None:
    QMessageBox.information(parent, title, text)


def ask_yes_no(parent: QWidget | None, title: str, text: str) -> bool:
    answer = QMessageBox.question(
        parent,
        title,
        text,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return answer == QMessageBox.StandardButton.Yes
