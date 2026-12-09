"""Confirmation dialog for write actions: shows exactly what will change."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.core.writes import PlannedChange
from diamante.qt.widgets import ICONS, ReadOnlyText


class ConfirmDialog(QDialog):
    """Modal. Accepted only through the confirm button, which stays disabled until the
    "I have checked" box is ticked, so a stray Enter key can never start a write."""

    def __init__(self, parent: QWidget | None, change: PlannedChange, *, dry_run: bool) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("write.confirm_title"))
        self.resize(700, 460)
        layout = QVBoxLayout(self)
        kind = "warning" if dry_run else "danger"
        head = QLabel(
            f"{ICONS[kind]} "
            + (t("write.dry_run_notice") if dry_run else t("write.confirm_heading"))
        )
        head.setWordWrap(True)
        head.setProperty("role", kind)
        layout.addWidget(head)
        self.text = ReadOnlyText(self)
        self.text.set_lines(change.describe(max_lines=500))
        self.text.setAccessibleName(t("write.confirm_title"))
        layout.addWidget(self.text, 1)
        self.checked = QCheckBox(t("write.checked"))
        layout.addWidget(self.checked)
        buttons = QDialogButtonBox()
        self.ok_btn = QPushButton(
            t("write.dry_run_button") if dry_run else t("write.confirm_button")
        )
        self.ok_btn.setEnabled(False)
        self.ok_btn.setAutoDefault(False)
        self.ok_btn.setDefault(False)
        buttons.addButton(self.ok_btn, QDialogButtonBox.ButtonRole.AcceptRole)
        cancel = buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        cancel.setText(t("dialog.cancel"))
        cancel.setDefault(True)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.checked.toggled.connect(self.ok_btn.setEnabled)
        self.checked.setFocus()

    def _ok(self) -> None:
        if self.checked.isChecked():
            self.accept()


def ask_confirmation(parent: QWidget | None, change: PlannedChange, *, dry_run: bool) -> bool:
    return ConfirmDialog(parent, change, dry_run=dry_run).exec() == QDialog.DialogCode.Accepted
