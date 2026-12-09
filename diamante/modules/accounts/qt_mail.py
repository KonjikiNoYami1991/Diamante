"""Account card tabs for mail handling: automatic reply, forwarding and send rights.

The tabs only show values and collect what the administrator wants; the page builds the
plan (``accounts.plans``) and runs it through ``PlanRunner`` like every other change.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from PySide6.QtCore import QDateTime
from PySide6.QtWidgets import (
    QCheckBox,
    QDateTimeEdit,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.core.values import parse_gentime
from diamante.modules.accounts import api, plans
from diamante.qt.page import MenuEntry, fit_columns, item_data, make_tree, set_tree_menu, tree_item
from diamante.qt.widgets import add_row, muted

DATE_FORMAT = "yyyy-MM-dd HH:mm"


def _text_box(height: int = 110) -> QPlainTextEdit:
    box = QPlainTextEdit()
    box.setTabChangesFocus(True)
    box.setMaximumHeight(height)
    return box


def split_addresses(text: str) -> list[str]:
    """Addresses separated by commas, semicolons, spaces or new lines."""
    return [a for a in text.replace(";", ",").replace("\n", ",").replace(" ", ",").split(",") if a]


class DateField(QWidget):
    """An optional local date and time: a check box turns the date on."""

    def __init__(self, label: str) -> None:
        super().__init__()
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.use = QCheckBox(label)
        self.edit = QDateTimeEdit()
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat(DATE_FORMAT)
        self.edit.setAccessibleName(label)
        self.edit.setDateTime(QDateTime.currentDateTime())
        self.edit.setEnabled(False)
        self.use.toggled.connect(self.edit.setEnabled)
        box.addWidget(self.use)
        box.addWidget(self.edit)
        box.addStretch(1)

    def set_value(self, when: datetime | None) -> None:
        self.use.setChecked(when is not None)
        if when is not None:
            self.edit.setDateTime(QDateTime.fromSecsSinceEpoch(int(when.timestamp())))

    def value(self) -> datetime | None:
        if not self.use.isChecked():
            return None
        return datetime.fromtimestamp(self.edit.dateTime().toSecsSinceEpoch()).astimezone()


class OutOfOfficeTab(QWidget):
    def __init__(self, save: QWidget) -> None:
        super().__init__()
        form = QFormLayout(self)
        self.enabled = QCheckBox(t("account.ooo.enabled"))
        form.addRow(self.enabled)
        self.start = DateField(t("account.ooo.from"))
        self.end = DateField(t("account.ooo.until"))
        form.addRow(self.start)
        form.addRow(self.end)
        self.reply = _text_box()
        add_row(form, t("account.ooo.reply"), self.reply)
        self.external = QCheckBox(t("account.ooo.external_enabled"))
        form.addRow(self.external)
        self.external_reply = _text_box(90)
        add_row(form, t("account.ooo.external_reply"), self.external_reply)
        form.addRow(muted(t("account.ooo.note")))
        form.addRow(save)

    def show_account(self, account: api.Account) -> None:
        self.enabled.setChecked(account.get("zimbraPrefOutOfOfficeReplyEnabled") == "TRUE")
        self.reply.setPlainText(account.get("zimbraPrefOutOfOfficeReply") or "")
        self.start.set_value(parse_gentime(account.get("zimbraPrefOutOfOfficeFromDate")))
        self.end.set_value(parse_gentime(account.get("zimbraPrefOutOfOfficeUntilDate")))
        self.external.setChecked(account.get("zimbraPrefOutOfOfficeExternalReplyEnabled") == "TRUE")
        self.external_reply.setPlainText(account.get("zimbraPrefOutOfOfficeExternalReply") or "")

    def collect(self) -> plans.OutOfOffice:
        return plans.OutOfOffice(
            enabled=self.enabled.isChecked(),
            reply=self.reply.toPlainText(),
            start=self.start.value(),
            end=self.end.value(),
            external_enabled=self.external.isChecked(),
            external_reply=self.external_reply.toPlainText(),
        )


class ForwardingTab(QWidget):
    def __init__(self, save: QWidget) -> None:
        super().__init__()
        form = QFormLayout(self)
        self.forward = QLineEdit()
        self.forward.setPlaceholderText("colleague@example.org")
        add_row(form, t("account.fwd.to"), self.forward)
        self.keep = QCheckBox(t("account.off.local_copy"))
        form.addRow("", self.keep)
        self.hidden = _text_box(90)
        self.hidden.setPlaceholderText("archive@example.org")
        add_row(form, t("account.fwd.hidden"), self.hidden)
        form.addRow(muted(t("account.fwd.note")))
        form.addRow(save)

    def show_account(self, account: api.Account) -> None:
        self.forward.setText(", ".join(account.values("zimbraPrefMailForwardingAddress")))
        self.keep.setChecked(account.get("zimbraPrefMailLocalDeliveryDisabled") != "TRUE")
        self.hidden.setPlainText("\n".join(account.values("zimbraMailForwardingAddress")))

    def collect(self) -> tuple[list[str], bool, list[str]]:
        return (
            split_addresses(self.forward.text()),
            self.keep.isChecked(),
            split_addresses(self.hidden.toPlainText()),
        )


class SendRightsTab(QWidget):
    def __init__(self, grant: QWidget, remove: QWidget, remove_selected: Callable[[], Any]) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        self.tree = make_tree(
            [t("account.rights.delegate"), t("account.rights.right"), t("account.rights.type")],
            multi=True,
        )
        self._remove_selected = remove_selected
        set_tree_menu(self.tree, self._menu)
        box.addWidget(self.tree, 1)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setVisible(False)
        box.addWidget(self.error)
        self.grantee = QLineEdit()
        self.grantee.setPlaceholderText("assistant@example.org")
        self.grantee.setAccessibleName(t("account.rights.delegate"))
        self.send_as = QCheckBox(t("account.rights.sendAs"))
        self.on_behalf = QCheckBox(t("account.rights.sendOnBehalfOf"))
        self.on_behalf.setChecked(True)
        row = QHBoxLayout()
        for w in (self.grantee, self.send_as, self.on_behalf, grant, remove):
            row.addWidget(w)
        box.addLayout(row)
        box.addWidget(muted(t("account.rights.note")))

    def _menu(self) -> list[MenuEntry]:
        if not self.tree.selectedItems():
            return []
        return [(t("account.rights.remove_selected"), self._remove_selected, True)]

    def show_grants(self, grants: list[api.SendGrant] | None, error: str = "") -> None:
        self.tree.clear()
        for g in grants or []:
            right = t(f"account.rights.{g.right}")
            if g.deny:
                right = t("account.rights.denied", right=right)
            self.tree.addTopLevelItem(tree_item((g.grantee, right, g.grantee_type), g))
        fit_columns(self.tree)
        self.error.setText(t("account.rights.unavailable", error=error) if error else "")
        self.error.setVisible(bool(error))

    def chosen_rights(self) -> tuple[str, ...]:
        boxes = ((self.send_as, "sendAs"), (self.on_behalf, "sendOnBehalfOf"))
        return tuple(right for box, right in boxes if box.isChecked())

    def selected(self) -> tuple[api.SendGrant, ...]:
        return tuple(item_data(i) for i in self.tree.selectedItems())
