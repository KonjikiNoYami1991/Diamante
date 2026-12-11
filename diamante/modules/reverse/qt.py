"""Reverse searches page (Qt). Read-only.

Enter a person and run: one tab per search (what they can open, for whom they can send,
who forwards mail to them, where they appear), each grouped by kind. Walking the
mailboxes for received shares shows its progress and can be stopped: the shares found
so far are kept and the page says the list is partial. Right-click an object to open
its card or to run the searches on another person.
"""

from __future__ import annotations

import queue
from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QTabWidget, QTreeWidget

from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules.audit_reports.model import RunControl
from diamante.modules.reverse import MODULE_ID
from diamante.modules.reverse.api import SEARCHES, Link, Result, reverse
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    add_group,
    fit_columns,
    item_data,
    make_tree,
    set_tree_menu,
)

KIND = "reverse"
POLL_MS = 150
COLUMNS = ("obj", "detail", "via", "where")
KINDS = {
    "access": ("grant", "share"),
    "send": ("send",),
    "forward": ("forward", "forward-hidden"),
    "appear": ("member", "owner", "alias", "contact"),
}


def link_values(link: Link) -> tuple[str, str, str, str]:
    detail = ("DENY " if link.deny else "") + link.detail
    return (link.obj, detail, link.via, link.where)


class ReversePage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "rev.title")
        self.result: Result | None = None
        self.control: RunControl | None = None
        self.events: queue.Queue[tuple[int, int, str]] = queue.Queue()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)

        self.name = QLineEdit()
        self.name.setPlaceholderText("name@example.org")
        self.name.setAccessibleName(t("rev.person"))
        self.name.setMinimumWidth(280)
        self.name.setClearButtonEnabled(True)
        self.name.returnPressed.connect(self.run)
        name_label = QLabel(t("rev.person"))
        name_label.setBuddy(self.name)
        self.all_domains = QCheckBox(t("rev.all_domains"))
        self.all_domains.setToolTip(t("rev.all_domains_hint"))
        self.shares = QCheckBox(t("rev.walk_shares"))
        self.shares.setChecked(True)
        self.shares.setToolTip(t("rev.walk_shares_hint"))
        self.shares.toggled.connect(lambda on: self.all_domains.setEnabled(on))
        self.run_btn = self.button("rev.run", self.run)
        self.stop_btn = self.button("rev.stop", self.stop, busy=False)
        self.stop_btn.setEnabled(False)
        self.root.addLayout(self.row(name_label, self.name, self.run_btn, self.stop_btn))
        self.root.addLayout(self.row(self.shares, self.all_domains))

        self.filter = QLineEdit()
        self.filter.setAccessibleName(t("cmp.filter").rstrip(":"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.render())
        filter_label = QLabel(t("cmp.filter"))
        filter_label.setBuddy(self.filter)
        self.root.addLayout(self.row(filter_label, self.filter))

        self.tabs = QTabWidget()
        self.tabs.setAccessibleName(t("rev.title"))
        self.trees: dict[str, QTreeWidget] = {}
        for search in SEARCHES:
            tree = make_tree([t(f"rev.col.{c}") for c in COLUMNS], multi=True)
            tree.setRootIsDecorated(True)
            tree.setAccessibleName(t(f"rev.tab.{search}"))
            set_tree_menu(tree, lambda tree=tree: self._menu(tree))
            self.trees[search] = tree
            self.tabs.addTab(tree, t(f"rev.tab.{search}"))
        self.root.addWidget(self.tabs, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.root.addWidget(self.note)
        self.root.addWidget(self.status)
        if hasattr(app, "register_opener"):
            app.register_opener(KIND, MODULE_ID, self.lookup)

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.reverse"), self.name.setFocus)]

    def lookup(self, name: str) -> None:
        """Opened from another page or "recently used": run the searches on ``name``."""
        self.name.setText(name)
        self.run()

    # -- run ---------------------------------------------------------------------
    def run(self) -> None:
        if self.busy or self.profile is None:
            return
        name = self.name.text().strip()
        if not name:
            self.status.set("warning", t("rev.need_name"))
            return
        profile = self.profile
        password = self.guard(self.password)
        if password is None:
            return
        all_domains = self.all_domains.isChecked()
        walk = self.shares.isChecked()
        control = RunControl(progress=lambda d, n, i: self.events.put((d, n, i)))
        self.control = control

        def work() -> Result:
            with SoapClient(profile, password) as client:
                client.login()
                return reverse(
                    client,
                    name,
                    SEARCHES,
                    all_domains=all_domains,
                    control=control,
                    walk_shares=walk,
                )

        def done(result: Result) -> None:
            self.result = result
            self.render()
            if hasattr(self.app, "remember"):
                self.app.remember(KIND, result.person.name)

        if self.start(work, done, text=t("rev.running"), failed_key="rev.failed"):
            self.stop_btn.setEnabled(walk)
            self.timer.start(POLL_MS)

    def set_busy(self, busy: bool, text: str = "") -> None:
        """Also ends the progress polling and the Stop button when the work is over."""
        super().set_busy(busy, text)
        if not busy:
            self.timer.stop()
            self.stop_btn.setEnabled(False)
            self.control = None

    def stop(self) -> None:
        if self.control is not None:
            self.control.cancel()
            self.stop_btn.setEnabled(False)
            self.status.set("busy", t("rev.stopping"))

    def poll(self) -> None:
        last = None
        while True:
            try:
                last = self.events.get_nowait()
            except queue.Empty:
                break
        if last is not None and self.busy:
            done, total, item = last
            self.status.set("busy", t("rev.progress", done=done, total=total, item=item))

    # -- results -----------------------------------------------------------------
    def render(self) -> None:
        needle = self.filter.text().strip().lower()
        result = self.result
        for index, search in enumerate(SEARCHES):
            tree = self.trees[search]
            tree.clear()
            shown = 0
            links = result.of(search) if result else []
            for kind in KINDS[search]:
                group = sorted(
                    (link for link in links if link.kind == kind),
                    key=lambda x: (x.via != "", x.obj.lower(), x.where),
                )
                rows = [
                    (link_values(link), (link.obj_type, link.obj), "danger" if link.deny else None)
                    for link in group
                ]
                shown += add_group(tree, t(f"rev.kind.{kind}"), rows, needle=needle)
            fit_columns(tree)
            self.tabs.setTabText(index, f"{t(f'rev.tab.{search}')} ({shown})")
        self.note.setText(self.notes())
        if result is None:
            return
        if result.links:
            self.status.set("ok", t("rev.count", count=len(result.links)))
        else:
            self.status.set("info", t("rev.none"))
        if result.stopped or result.truncated or result.mailboxes_failed:
            self.status.set("warning", t("rev.partial"))

    def notes(self) -> str:
        result = self.result
        if result is None:
            return ""
        lines = [t("rev.person_of", name=result.person.name)]
        if result.walked:
            scope = t("rev.scope_all") if result.all_domains else result.person.domain
            lines.append(t("rev.walked", count=result.mailboxes_walked, scope=scope))
        else:
            lines.append(t("rev.not_walked"))
        if result.stopped:
            lines.append(t("rev.stopped"))
        if result.truncated:
            lines.append(t("rev.truncated"))
        if result.mailboxes_failed:
            lines.append(t("rev.failed_mailboxes", count=len(result.mailboxes_failed)))
        return "\n".join(lines)

    # -- right-click -------------------------------------------------------------
    def _menu(self, tree: QTreeWidget) -> list[MenuEntry]:
        picked = [item_data(i) for i in tree.selectedItems()]
        objects = [d for d in picked if isinstance(d, tuple)]
        if len(objects) != 1:
            return []
        obj_type, name = objects[0]
        entries: list[MenuEntry] = []
        if obj_type in getattr(self.app, "openers", {}):
            entries.append(
                (
                    t("rev.open", kind=t(f"qt.kind.{obj_type}")),
                    lambda: self.app.open_object(obj_type, name),
                    False,
                )
            )
        if obj_type == "account":
            entries.append((t("rev.lookup_this"), lambda: self.lookup(name), False))
        return entries

    def shutdown(self) -> None:
        self.stop()
