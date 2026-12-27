"""Every dialog of Diamante follows the same hierarchy and manners:

- it belongs to the window it was opened from (``parent.window()``): it stays above
  that window, moves and closes with it, and a dialog opened from a dialog belongs
  to that dialog;
- it is modal to its own window only (``WindowModal``), never to the whole program;
- it opens centred on that window;
- Esc cancels; the safe answer is the default one where a choice can lose work;
- buttons are in the interface language (Qt's own translations are not shipped);
- when it closes, the keyboard focus goes back to the control it came from.

Use :class:`Dialog` as the base of a dialog and :func:`ask`, :func:`message`,
:func:`ask_line`, :func:`ask_text` instead of the static helpers of ``QMessageBox`` /
``QInputDialog``.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from diamante.core.i18n import t


def owner_of(parent: QWidget | None) -> QWidget | None:
    """The window a dialog belongs to: the window of ``parent``, else the active one."""
    if parent is not None:
        return parent.window()
    return QApplication.activeWindow()


def centre(dialog: QWidget) -> None:
    owner = dialog.parentWidget()
    if owner is None or not owner.isVisible():
        return
    dialog.adjustSize()
    frame = dialog.frameGeometry()
    frame.moveCenter(owner.frameGeometry().center())
    dialog.move(frame.topLeft())


def _run(dialog: QDialog) -> int:
    """Show ``dialog`` modally, centred, and give the focus back afterwards."""
    back = QApplication.focusWidget()
    dialog.setWindowModality(Qt.WindowModality.WindowModal)
    centre(dialog)
    try:
        return dialog.exec()
    finally:
        if back is not None and isValid(back) and back.isVisible():
            back.setFocus(Qt.FocusReason.PopupFocusReason)


class Dialog(QDialog):
    """Base of every dialog (see the module notes)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(owner_of(parent))
        self.setWindowModality(Qt.WindowModality.WindowModal)

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        centre(self)

    def exec(self) -> int:
        back = QApplication.focusWidget()
        try:
            return super().exec()
        finally:
            if back is not None and isValid(back) and back.isVisible():
                back.setFocus(Qt.FocusReason.PopupFocusReason)


_ICONS = {
    "question": QMessageBox.Icon.Question,
    "warning": QMessageBox.Icon.Warning,
    "error": QMessageBox.Icon.Critical,
    "info": QMessageBox.Icon.Information,
}


def _box(parent: QWidget | None, kind: str, title: str, text: str) -> QMessageBox:
    box = QMessageBox(owner_of(parent))
    box.setIcon(_ICONS[kind])
    box.setWindowTitle(title)
    box.setText(text)
    box.setAccessibleName(title)
    box.setAccessibleDescription(text)
    return box


def ask(
    parent: QWidget | None,
    title: str,
    text: str,
    yes: str,
    no: str | None = None,
    *,
    kind: str = "question",
    safe_default: bool = True,
) -> bool:
    """A question with two answers in words. Esc means ``no``; ``no`` is also the
    default button unless ``safe_default`` is False."""
    box = _box(parent, kind, title, text)
    yes_btn = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
    no_btn = box.addButton(no or t("dialog.cancel"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(no_btn if safe_default else yes_btn)
    box.setEscapeButton(no_btn)
    _run(box)
    return box.clickedButton() is yes_btn


def message(parent: QWidget | None, kind: str, title: str, text: str) -> None:
    """A message with one Close button (``kind``: info, warning, error)."""
    box = _box(parent, kind, title, text)
    close = box.addButton(t("dialog.close"), QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(close)
    box.setEscapeButton(close)
    _run(box)


def ask_line(
    parent: QWidget | None,
    title: str,
    label: str,
    value: str = "",
    *,
    password: bool = False,
) -> str | None:
    """One line typed by the administrator; None when cancelled."""
    dialog = QInputDialog(owner_of(parent))
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setTextValue(value)
    dialog.setTextEchoMode(QLineEdit.EchoMode.Password if password else QLineEdit.EchoMode.Normal)
    dialog.setOkButtonText(t("dialog.ok"))
    dialog.setCancelButtonText(t("dialog.cancel"))
    dialog.setAccessibleName(title)
    accepted = _run(dialog) == QDialog.DialogCode.Accepted
    text = dialog.textValue()
    dialog.deleteLater()
    return text if accepted else None


class TextDialog(Dialog):
    """Several lines typed by the administrator (a long text, or one value per line)."""

    def __init__(self, parent: QWidget | None, title: str, label: str, value: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setAccessibleName(title)
        box = QVBoxLayout(self)
        hint = QLabel(label)
        hint.setWordWrap(True)
        box.addWidget(hint)
        self.text = QPlainTextEdit()
        self.text.setPlainText(value)
        self.text.setAccessibleName(title)
        self.text.setTabChangesFocus(True)
        hint.setBuddy(self.text)
        box.addWidget(self.text, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("dialog.ok"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("dialog.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.resize(560, 360)


def ask_text(parent: QWidget | None, title: str, label: str, value: str = "") -> str | None:
    """Several lines typed by the administrator; None when cancelled."""
    dialog = TextDialog(parent, title, label, value)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    text = dialog.text.toPlainText()
    dialog.deleteLater()
    return text if accepted else None
