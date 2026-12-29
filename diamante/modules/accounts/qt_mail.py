"""Account card tabs for mail handling: automatic reply, forwarding, send rights and
access to the mailbox (folder shares, e.g. for a shared mailbox such as office@).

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
    QComboBox,
    QDateTimeEdit,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.core.values import parse_gentime
from diamante.modules.accounts import api, plans, shares, text
from diamante.modules.audit_reports.api import Share
from diamante.qt.card import AttributeTable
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
        # two short rows: they fit beside the list of sections of the card
        row = QHBoxLayout()
        for w in (self.grantee, self.send_as, self.on_behalf):
            row.addWidget(w)
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(grant)
        row.addWidget(remove)
        row.addStretch(1)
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


class AccessTab(QWidget):
    """Who may open the mailbox's folders: shares read with GetShareInfo; giving or
    removing access is a plan run through delegated access (see ``accounts.shares``)."""

    FOLDERS = (shares.ROOT, "/Inbox", "/Sent", "/Calendar", "/Contacts")

    def __init__(self, grant: QWidget, remove: QWidget, remove_selected: Callable[[], Any]) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        self.tree = make_tree(
            [
                t("account.access.who"),
                t("account.access.folder"),
                t("account.access.level"),
                t("account.rights.type"),
            ],
            multi=True,
        )
        self.tree.setAccessibleName(t("account.tab.access"))
        self._remove_selected = remove_selected
        set_tree_menu(self.tree, self._menu)
        box.addWidget(self.tree, 1)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setVisible(False)
        box.addWidget(self.error)
        form = QFormLayout()
        self.grantee = QLineEdit()
        self.grantee.setPlaceholderText("colleague@example.org")
        add_row(form, t("account.access.who"), self.grantee)
        self.grantee_type = QComboBox()
        for gt in shares.GRANTEE_TYPES:
            self.grantee_type.addItem(t(f"account.access.gt.{gt}"), gt)
        add_row(form, t("account.rights.type"), self.grantee_type)
        self.folder = QComboBox()
        self.folder.setEditable(True)
        for folder in self.FOLDERS:
            self.folder.addItem(self.folder_label(folder), folder)
        self.folder.setCurrentIndex(1)
        add_row(form, t("account.access.folder"), self.folder)
        self.level = QComboBox()
        for level, letters in shares.LEVELS.items():
            self.level.addItem(f"{t(f'account.access.level.{level}')} ({letters})", level)
        add_row(form, t("account.access.level"), self.level)
        buttons = QHBoxLayout()
        buttons.addWidget(grant)
        buttons.addWidget(remove)
        buttons.addStretch(1)
        form.addRow("", buttons)
        box.addLayout(form)
        note = muted(t("account.access.note"))
        note.setWordWrap(True)
        box.addWidget(note)

    @staticmethod
    def folder_label(folder: str) -> str:
        return t("account.access.whole") if folder == shares.ROOT else folder

    def _menu(self) -> list[MenuEntry]:
        if not self.tree.selectedItems():
            return []
        return [(t("account.access.remove_selected"), self._remove_selected, True)]

    def show_shares(self, found: list[Share] | None, error: str = "") -> None:
        self.tree.clear()
        for s in found or []:
            level = shares.level_of(s.rights)
            shown = f"{t(f'account.access.level.{level}')} ({s.rights})" if level else s.rights
            folder = self.folder_label(shares.normalize_folder(s.folder_path))
            who = s.grantee_name or s.grantee_display or s.grantee_type
            self.tree.addTopLevelItem(tree_item((who, folder, shown, s.grantee_type), s))
        fit_columns(self.tree)
        self.error.setText(t("account.access.unavailable", error=error) if error else "")
        self.error.setVisible(bool(error))

    def chosen_folder(self) -> str:
        text = self.folder.currentText().strip()
        index = self.folder.findText(text)
        if index >= 0 and self.folder.itemData(index):
            return str(self.folder.itemData(index))
        return shares.normalize_folder(text)

    def selected(self) -> tuple[Share, ...]:
        return tuple(item_data(i) for i in self.tree.selectedItems())


# Attributes edited on the General tab, in the order of the form.
GENERAL_TEXT = ("givenName", "sn", "displayName", "description")
GENERAL_EDITED = (*GENERAL_TEXT, "zimbraNotes", "zimbraCOSId", "zimbraHideInGal")


class GeneralTab(QWidget):
    """General data: one field per attribute that can be changed, then the rest of the
    general information (read only) in words."""

    def __init__(self, save: QWidget) -> None:
        super().__init__()
        box = QHBoxLayout(self)  # the form on the left, the rest on the right
        edit = QGroupBox(t("account.general.edit"))
        form = QFormLayout(edit)
        self.fields: dict[str, QLineEdit] = {}
        for attr in GENERAL_TEXT:
            field = QLineEdit()
            field.setClearButtonEnabled(True)
            add_row(form, text.label(attr) + ":", field)
            self.fields[attr] = field
        self.fields["displayName"].setToolTip(t("account.general.display_hint"))
        self.cos = QComboBox()
        self.cos.setToolTip(t("account.general.cos_hint"))
        add_row(form, text.label("zimbraCOSId") + ":", self.cos)
        self.hidden = QCheckBox(t("account.general.hide"))
        self.hidden.setToolTip(t("account.general.hide_hint"))
        form.addRow("", self.hidden)
        self.notes = _text_box(80)
        add_row(form, text.label("zimbraNotes") + ":", self.notes)
        form.addRow(save)
        box.addWidget(edit, 3)
        info = QGroupBox(t("account.general.info"))
        info_box = QVBoxLayout(info)
        self.info = AttributeTable()
        self.info.setAccessibleName(t("account.general.info"))
        info_box.addWidget(self.info)
        box.addWidget(info, 2)
        self._hidden_before = ""

    def show_account(self, account: api.Account, cos: list[api.Cos]) -> None:
        for attr, field in self.fields.items():
            field.setText(account.get(attr) or "")
        self.notes.setPlainText(account.get("zimbraNotes") or "")
        self.cos.clear()
        self.cos.addItem(t("account.general.cos_default"), "")
        for c in sorted(cos, key=lambda c: c.name.lower()):
            self.cos.addItem(c.name, c.id)
        current = account.get("zimbraCOSId") or ""
        index = self.cos.findData(current)
        if index < 0 and current:  # a class of service this login cannot list
            self.cos.addItem(current, current)
            index = self.cos.count() - 1
        self.cos.setCurrentIndex(max(index, 0))
        self._hidden_before = account.get("zimbraHideInGal") or ""
        self.hidden.setChecked(self._hidden_before == "TRUE")
        shown = [a for a in api.ACCOUNT_ATTRS if a not in GENERAL_EDITED]
        self.info.set_rows(
            [("ID", account.id), *text.rows(account, {c.id: c.name for c in cos}, shown)]
        )

    def clear(self) -> None:
        for field in self.fields.values():
            field.clear()
        self.notes.clear()
        self.cos.clear()
        self.hidden.setChecked(False)
        self.info.set_rows([])

    def collect(self) -> dict[str, api.AttrValue]:
        """The wanted values ("" removes the attribute); unchanged ones are dropped by
        ``plans.plan_modify``."""
        wanted: dict[str, api.AttrValue] = {
            attr: field.text().strip() for attr, field in self.fields.items()
        }
        wanted["zimbraNotes"] = self.notes.toPlainText().strip()
        wanted["zimbraCOSId"] = self.cos.currentData() or ""
        if self.hidden.isChecked():
            wanted["zimbraHideInGal"] = "TRUE"
        else:  # never write FALSE where nothing was set
            wanted["zimbraHideInGal"] = "FALSE" if self._hidden_before else ""
        return wanted
