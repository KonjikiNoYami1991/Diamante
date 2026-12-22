"""Features and preferences tab of the account card: every feature and preference of
the catalogue in its group, one control each, with where its value comes from (the
account itself or its class of service). Only what changes is sent."""

from __future__ import annotations

import re
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHeaderView,
    QLayout,
    QLineEdit,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.modules.accounts import api, features
from diamante.modules.accounts.features import Feature
from diamante.modules.domains.forms import DurationField
from diamante.qt.page import MenuEntry, set_tree_menu
from diamante.qt.widgets import muted

ROLE_NAME = Qt.ItemDataRole.UserRole
_SPLIT = re.compile(r"[,\n]+")


class Editor:
    """One control and how to read / write its values."""

    def __init__(
        self, widget: QWidget, get: Callable[[], list[str]], put: Callable[[list[str]], None]
    ) -> None:
        self.widget, self.get, self.put = widget, get, put


def editor_for(feature: Feature) -> Editor:
    if feature.type == "boolean":
        box = QCheckBox(t("account.features.on"))
        return Editor(
            box,
            lambda: ["TRUE" if box.isChecked() else "FALSE"],
            lambda v: box.setChecked(bool(v) and v[0].upper() == "TRUE"),
        )
    if feature.type == "enum" and not feature.multi:
        combo = QComboBox()

        def put_enum(values: list[str]) -> None:
            combo.clear()
            combo.addItem(t("account.features.not_set"), "")
            for value in feature.values:
                combo.addItem(features.value_words(feature, value), value)
            current = values[0] if values else ""
            if combo.findData(current) < 0:
                combo.addItem(current, current)
            combo.setCurrentIndex(combo.findData(current))

        return Editor(combo, lambda: [combo.currentData()] if combo.currentData() else [], put_enum)
    if feature.type == "integer":
        spin = QSpinBox()
        spin.setRange(
            feature.min if feature.min is not None else -1,
            feature.max if feature.max is not None else 2_000_000_000,
        )
        return Editor(
            spin,
            lambda: [str(spin.value())],
            lambda v: spin.setValue(int(v[0]) if v and v[0].lstrip("-").isdigit() else 0),
        )
    if feature.type == "duration":
        field = DurationField()
        return Editor(field, lambda: [field.value()], lambda v: field.set_value(v[0] if v else ""))
    line = QLineEdit()
    if feature.max is not None:
        line.setMaxLength(feature.max)
    if feature.multi or feature.type == "enum":
        line.setPlaceholderText(t("account.features.many"))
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


class FeaturesTab(QWidget):
    def __init__(self, save: QLayout) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(t("account.features.filter"))
        self.filter.setAccessibleName(t("account.features.filter"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.apply_filter())
        self.only_own = QCheckBox(t("account.features.only_own"))
        self.only_own.toggled.connect(lambda _c: self.apply_filter())
        top = QWidget()
        row = QVBoxLayout(top)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.filter)
        row.addWidget(self.only_own)
        box.addWidget(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(
            [
                t("account.features.col.setting"),
                t("account.features.col.value"),
                t("account.features.col.from"),
            ]
        )
        self.tree.setAccessibleName(t("account.tab.features"))
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tree.header().setStretchLastSection(True)
        set_tree_menu(self.tree, self._menu)
        box.addWidget(self.tree, 1)
        self.note = muted(t("account.features.note"))
        box.addWidget(self.note)
        box.addLayout(save)
        self.editors: dict[str, Editor] = {}
        self.items: dict[str, QTreeWidgetItem] = {}
        self.values = features.Values()
        self._shown: dict[str, list[str]] = {}
        self.inherit: set[str] = set()
        self._build()

    def _build(self) -> None:
        bold = QFont(self.tree.font())
        bold.setBold(True)
        heads: dict[str, QTreeWidgetItem] = {}
        for feature in features.catalog():
            head = heads.get(feature.group)
            if head is None:
                head = QTreeWidgetItem([t(f"feat.group.{feature.group}")])
                head.setFont(0, bold)
                self.tree.addTopLevelItem(head)
                head.setFirstColumnSpanned(True)
                heads[feature.group] = head
            item = QTreeWidgetItem([feature.label, "", ""])
            item.setData(0, ROLE_NAME, feature.name)
            item.setToolTip(0, feature.name)
            head.addChild(item)
            editor = editor_for(feature)
            editor.widget.setAccessibleName(feature.label)
            self.tree.setItemWidget(item, 1, editor.widget)
            self.editors[feature.name] = editor
            self.items[feature.name] = item
        self.tree.expandAll()
        self.tree.setColumnWidth(0, 360)
        self.tree.setColumnWidth(1, 300)

    def show_values(self, values: features.Values | None) -> None:
        self.values = values or features.Values()
        self.inherit = set()
        for name, editor in self.editors.items():
            editor.put(list(self.values.effective.get(name, [])))
            self._shown[name] = editor.get()
            self._origin(name)
        self.apply_filter()

    def _origin(self, name: str) -> None:
        item = self.items[name]
        if name in self.inherit:
            text = t("account.features.from.will_inherit")
        elif self.values.own.get(name):
            text = t("account.features.from.account")
        elif self.values.effective.get(name):
            text = t("account.features.from.cos")
        else:
            text = t("account.features.from.none")
        item.setText(2, text)

    def apply_filter(self) -> None:
        needle = self.filter.text().strip().lower()
        own_only = self.only_own.isChecked()
        for i in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(i)
            shown = 0
            for j in range(head.childCount()):
                item = head.child(j)
                name = str(item.data(0, ROLE_NAME))
                hay = f"{item.text(0)} {name}".lower()
                hide = (bool(needle) and needle not in hay) or (
                    own_only and not self.values.own.get(name)
                )
                item.setHidden(hide)
                shown += not hide
            head.setHidden(shown == 0)

    def _menu(self) -> list[MenuEntry]:
        item = self.tree.currentItem()
        name = item.data(0, ROLE_NAME) if item is not None else None
        if not name:
            return []
        return [
            (
                t("account.features.inherit"),
                lambda n=name: self.set_inherit(n),
                bool(self.values.own.get(name)),
            )
        ]

    def set_inherit(self, name: str) -> None:
        """Back to the class of service: the account's own value is removed on Save."""
        self.inherit.add(name)
        self._origin(name)

    def changed(self) -> dict[str, api.AttrValue]:
        out: dict[str, api.AttrValue] = {}
        for name, editor in self.editors.items():
            if name in self.inherit:
                out[name] = []
                continue
            now = editor.get()
            if now != self._shown.get(name):
                out[name] = now
        return out

    def own_account(self, account: api.Account) -> api.Account:
        """The account with only its own feature values (what a change compares with)."""
        return api.Account(account.name, account.id, dict(self.values.own))
