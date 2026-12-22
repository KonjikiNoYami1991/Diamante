"""Who-has-access page (Qt). Read-only.

Results are a table grouped by kind of access; a denied right is marked in words
("DENY") and in colour. Right-click a person to open their account card or to ask who
has access to them in turn.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QCheckBox, QComboBox, QLabel, QLineEdit

from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules.whohas import MODULE_ID
from diamante.modules.whohas.api import TARGETS, AccessEntry, lookup
from diamante.modules.whohas.text import permission_text, who_type_text
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    add_group,
    fit_columns,
    item_data,
    make_tree,
    set_tree_menu,
)

KIND_ORDER = ("grant", "domain-grant", "owner", "share", "member")
COLUMNS = ("who", "type", "permission", "on", "via")
KIND = "whohas"


class WhoHasPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "who.title")
        self.entries: list[AccessEntry] = []

        self.target = QComboBox()
        for key in TARGETS:
            self.target.addItem(t(f"who.target.{key}"), key)
        self.target.setAccessibleName(t("who.col.on"))
        self.target.currentIndexChanged.connect(lambda _i: self.on_target())
        self.name = QLineEdit()
        self.name.setPlaceholderText("name@example.org")
        self.name.setAccessibleName("name@example.org")
        self.name.setMinimumWidth(280)
        self.name.setClearButtonEnabled(True)
        self.name.returnPressed.connect(self.run)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("/Calendar")
        self.folder.setAccessibleName(t("who.folder").rstrip(":"))
        self.folder_label = QLabel(t("who.folder"))
        self.folder_label.setBuddy(self.folder)
        self.expand = QCheckBox(t("who.expand"))
        self.members = QCheckBox(t("who.members"))
        self.members.setChecked(True)
        self.run_btn = self.primary(self.button("who.run", self.run))
        self.root.addLayout(
            self.row(self.target, self.name, self.folder_label, self.folder, self.run_btn)
        )

        self.filter = QLineEdit()
        self.filter.setAccessibleName(t("cmp.filter").rstrip(":"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.render())
        filter_label = QLabel(t("cmp.filter"))
        filter_label.setBuddy(self.filter)
        # the options, then the filter of the results on the right: no row of its own
        options = self.row(self.expand, self.members)
        options.addWidget(filter_label)
        options.addWidget(self.filter)
        self.root.addLayout(options)

        self.tree = make_tree(
            [t(f"who.col.{c}") for c in COLUMNS], multi=True, empty=t("empty.whohas")
        )
        self.tree.setRootIsDecorated(True)
        self.tree.setAccessibleName(t("who.title"))
        set_tree_menu(self.tree, self._menu)
        self.root.addWidget(self.tree, 1)
        self.root.addWidget(self.status)
        self.on_target()
        if hasattr(app, "register_opener"):
            app.register_opener(KIND, MODULE_ID, self.lookup_account)

    @property
    def target_id(self) -> str:
        return str(self.target.currentData())

    def on_target(self) -> None:
        # what does not apply to the target is hidden, not just disabled
        for widget in (self.folder_label, self.folder):
            widget.setHidden(self.target_id != "folder")
        self.members.setHidden(self.target_id != "dl")

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.whohas"), self.name.setFocus)]

    def lookup_account(self, name: str) -> None:
        """Opened from another page or "recently used": who has access to this account."""
        self.target.setCurrentIndex(TARGETS.index("account"))
        self.name.setText(name)
        self.run()

    # -- run ---------------------------------------------------------------------
    def run(self) -> None:
        if self.busy or self.profile is None:
            return
        name = self.name.text().strip()
        target = self.target_id
        folder = self.folder.text().strip() if target == "folder" else None
        if not name or (target == "folder" and not folder):
            self.status.set("warning", t("who.need_name"))
            return
        profile = self.profile
        password = self.guard(self.password)
        if password is None:
            return
        expand, members = self.expand.isChecked(), self.members.isChecked()

        def work() -> list[AccessEntry]:
            with SoapClient(profile, password) as client:
                client.login()
                return lookup(
                    client, target, name, folder=folder, expand=expand, include_members=members
                )

        def done(result: list[AccessEntry]) -> None:
            self.entries = result
            self.render()
            if hasattr(self.app, "remember") and target == "account":
                self.app.remember(KIND, name)

        self.start(work, done, text=t("who.running"), failed_key="who.failed")

    def render(self) -> None:
        self.tree.clear()
        needle = self.filter.text().strip().lower()
        shown = 0
        for kind in KIND_ORDER:
            group = sorted(
                (e for e in self.entries if e.kind == kind),
                key=lambda x: (x.via != "", x.who.lower(), x.what),
            )
            rows = [
                (
                    (
                        e.who,
                        who_type_text(e.who_type),
                        permission_text(e),
                        e.what,
                        e.via,
                    ),
                    e.who,
                    "danger" if e.deny else None,
                )
                for e in group
            ]
            shown += add_group(self.tree, t(f"who.kind.{kind}"), rows, needle=needle)
        fit_columns(self.tree)
        if self.entries:
            self.status.set("info", t("who.count", count=shown))
        else:
            self.status.set("info", t("who.none"))

    # -- right-click -------------------------------------------------------------
    def selected_people(self) -> list[str]:
        return [
            str(item_data(i)) for i in self.tree.selectedItems() if "@" in str(item_data(i) or "")
        ]

    def _menu(self) -> list[MenuEntry]:
        people = self.selected_people()
        if len(people) != 1:
            return []
        who = people[0]
        entries: list[MenuEntry] = []
        if "account" in getattr(self.app, "openers", {}):
            entries.append(
                (t("qt.open_account"), lambda: self.app.open_object("account", who), False)
            )
        entries.append((t("who.lookup_this"), lambda: self.lookup_account(who), False))
        if "reverse" in getattr(self.app, "openers", {}):
            entries.append(
                (t("rev.lookup_this"), lambda: self.app.open_object("reverse", who), False)
            )
        return entries
