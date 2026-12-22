"""A settings tree: every attribute of a catalogue (``core/attrcat.py``) in its group,
one control each, with where its value comes from, a search box and "only those set
here". Used by the Features and preferences tab of the account card and by the
Servers and configuration page. Only what changes is returned by ``changed()``."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QFont, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLayout,
    QLineEdit,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diamante.core.attrcat import Attr, Values
from diamante.core.i18n import t
from diamante.core.values import parse_gentime
from diamante.modules.accounts.plans import to_gentime
from diamante.modules.accounts.qt_mail import DateField
from diamante.modules.domains.forms import DurationField
from diamante.qt.page import MenuEntry, set_tree_menu
from diamante.qt.widgets import muted

ROLE_NAME = Qt.ItemDataRole.UserRole
_SPLIT = re.compile(r"[,\n]+")
INT_MAX = 2_147_483_647


@dataclass(frozen=True)
class Words:
    """What the tree says, by catalogue: where a value comes from and how to undo it."""

    own: str  # set on this object
    inherited: str  # comes from elsewhere (class of service, global configuration)
    unset: str  # not set anywhere
    will_inherit: str  # removed on save
    inherit_menu: str  # right-click entry
    only_own: str  # filter check box
    note: str


class Editor:
    """One control and how to read / write its values."""

    def __init__(
        self, widget: QWidget, get: Callable[[], list[str]], put: Callable[[list[str]], None]
    ) -> None:
        self.widget, self.get, self.put = widget, get, put


def editor_for(attr: Attr) -> Editor:
    if attr.type == "boolean":
        box = QCheckBox(t("attrtree.on"))
        return Editor(
            box,
            lambda: ["TRUE" if box.isChecked() else "FALSE"],
            lambda v: box.setChecked(bool(v) and v[0].upper() == "TRUE"),
        )
    if attr.type == "enum" and not attr.multi:
        combo = QComboBox()

        def put_enum(values: list[str]) -> None:
            combo.clear()
            combo.addItem(t("attrtree.not_set"), "")
            for value in attr.values:
                combo.addItem(attr.words(value), value)
            current = values[0] if values else ""
            if combo.findData(current) < 0:
                combo.addItem(current, current)
            combo.setCurrentIndex(combo.findData(current))

        return Editor(combo, lambda: [combo.currentData()] if combo.currentData() else [], put_enum)
    if attr.type in ("integer", "port") and not attr.multi:
        spin = QSpinBox()
        low = attr.min if attr.min is not None else (0 if attr.type == "port" else -1)
        high = attr.max if attr.max is not None else (65535 if attr.type == "port" else INT_MAX)
        unset = max(low, -INT_MAX) - 1  # shown as "(not set)"
        spin.setRange(unset, min(high, INT_MAX))
        spin.setSpecialValueText(t("attrtree.not_set"))

        def get_int() -> list[str]:
            return [] if spin.value() == unset else [str(spin.value())]

        def put_int(values: list[str]) -> None:
            raw = values[0] if values else ""
            spin.setValue(int(raw) if raw.lstrip("-").isdigit() else unset)

        return Editor(spin, get_int, put_int)
    if attr.type == "duration" and not attr.multi:
        field = DurationField()
        field.number.setMinimum(-1)
        field.number.setSpecialValueText(t("attrtree.not_set"))

        def get_duration() -> list[str]:
            return [] if field.number.value() < 0 else [field.value()]

        def put_duration(values: list[str]) -> None:
            field.set_value(values[0] if values else "")
            if not values:
                field.number.setValue(-1)

        return Editor(field, get_duration, put_duration)
    if attr.type == "gentime" and not attr.multi:
        date = DateField(t("attrtree.set_date"))

        def get_date() -> list[str]:
            when = date.value()
            return [to_gentime(when)] if when is not None else []

        return Editor(date, get_date, lambda v: date.set_value(parse_gentime(v[0] if v else None)))
    line = QLineEdit()
    if attr.type == "long" and not attr.multi:
        line.setValidator(QRegularExpressionValidator(QRegularExpression(r"-?\d{0,19}")))
    elif attr.max is not None and attr.type not in ("integer", "long", "port"):
        line.setMaxLength(attr.max)
    if attr.multi:
        line.setPlaceholderText(t("attrtree.many"))
        return Editor(
            line,
            lambda: [x.strip() for x in _SPLIT.split(line.text()) if x.strip()],
            lambda v: line.setText(", ".join(v)),
        )
    return Editor(
        line,
        lambda: [line.text().strip()] if line.text().strip() else [],
        lambda v: line.setText(v[0] if v else ""),
    )


class AttrTree(QWidget):
    def __init__(
        self, attrs: Iterable[Attr], save: QLayout, words: Words, accessible_name: str
    ) -> None:
        super().__init__()
        self.words = words
        self.attrs = {a.name: a for a in attrs}
        box = QVBoxLayout(self)
        top = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(t("attrtree.filter"))
        self.filter.setAccessibleName(t("attrtree.filter"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.apply_filter())
        self.only_own = QCheckBox(words.only_own)
        self.only_own.toggled.connect(lambda _c: self.apply_filter())
        top.addWidget(self.filter, 1)
        top.addWidget(self.only_own)
        box.addLayout(top)
        self.restart = any(a.restart for a in self.attrs.values())
        heads = [t("attrtree.col.setting"), t("attrtree.col.value"), t("attrtree.col.from")]
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(heads + ([t("attrtree.col.restart")] if self.restart else []))
        self.tree.setAccessibleName(accessible_name)
        self.tree.setAlternatingRowColors(True)
        header = self.tree.header()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        set_tree_menu(self.tree, self._menu)
        box.addWidget(self.tree, 1)
        box.addWidget(muted(words.note))
        box.addLayout(save)
        self.editors: dict[str, Editor] = {}
        self.items: dict[str, QTreeWidgetItem] = {}
        self.heads: dict[str, QTreeWidgetItem] = {}
        self.values = Values()
        self._shown: dict[str, list[str]] = {}
        self.inherit: set[str] = set()
        self.allowed: set[str] = set(self.attrs)
        self._build()

    def _build(self) -> None:
        bold = QFont(self.tree.font())
        bold.setBold(True)
        for attr in self.attrs.values():
            head = self.heads.get(attr.group)
            if head is None:
                head = QTreeWidgetItem([attr.group_label])
                head.setFont(0, bold)
                self.tree.addTopLevelItem(head)
                head.setFirstColumnSpanned(True)
                self.heads[attr.group] = head
            item = QTreeWidgetItem([attr.label, "", ""])
            item.setData(0, ROLE_NAME, attr.name)
            item.setToolTip(0, attr.name)
            if attr.restart:
                item.setText(3, ", ".join(attr.restart))
            head.addChild(item)
            editor = editor_for(attr)
            editor.widget.setAccessibleName(attr.label)
            self.tree.setItemWidget(item, 1, editor.widget)
            self.editors[attr.name] = editor
            self.items[attr.name] = item
        self.tree.expandAll()
        self.tree.setColumnWidth(0, 280)
        self.tree.setColumnWidth(1, 240)
        self.tree.setColumnWidth(2, 190)

    def show_values(self, values: Values | None, allowed: Iterable[str] | None = None) -> None:
        """Show ``values``; ``allowed`` limits the rows (e.g. what a server may set)."""
        self.values = values or Values()
        self.allowed = set(self.attrs) if allowed is None else set(allowed)
        self.inherit = set()
        for name, editor in self.editors.items():
            editor.put(list(self.values.effective.get(name, [])))
            self._shown[name] = editor.get()
            self._origin(name)
        self.apply_filter()

    def _origin(self, name: str) -> None:
        if name in self.inherit:
            text = self.words.will_inherit
        elif self.values.own.get(name):
            text = self.words.own
        elif self.values.effective.get(name):
            text = self.words.inherited
        else:
            attr = self.attrs[name]
            shown = ", ".join(attr.words(v) for v in attr.default if v != "")
            text = t("attrtree.default", value=shown) if shown else self.words.unset
        self.items[name].setText(2, text)
        self.items[name].setToolTip(2, text)

    def apply_filter(self) -> None:
        needle = self.filter.text().strip().lower()
        own_only = self.only_own.isChecked()
        for head in self.heads.values():
            shown = 0
            for j in range(head.childCount()):
                item = head.child(j)
                name = str(item.data(0, ROLE_NAME))
                hay = f"{item.text(0)} {name}".lower()
                hide = (
                    name not in self.allowed
                    or (bool(needle) and needle not in hay)
                    or (own_only and not self.values.own.get(name))
                )
                item.setHidden(hide)
                shown += not hide
            head.setHidden(shown == 0)

    def _menu(self) -> list[MenuEntry]:
        item = self.tree.currentItem()
        name = item.data(0, ROLE_NAME) if item is not None else None
        if not name:
            return []
        can = bool(self.values.own.get(name)) and name not in self.inherit
        return [(self.words.inherit_menu, lambda n=name: self.set_inherit(n), can)]

    def set_inherit(self, name: str) -> None:
        """Remove the value set here on Save (back to the inherited or default value)."""
        self.inherit.add(name)
        self._origin(name)

    def changed(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for name, editor in self.editors.items():
            if name not in self.allowed:
                continue
            if name in self.inherit:
                out[name] = []
                continue
            now = editor.get()
            if now != self._shown.get(name):
                out[name] = now
        return out
