"""The list on the left of an object page (accounts, distribution lists): a filter,
"List" and the objects found (SearchDirectory through ``finder.api``), with name,
status in words and display name. A click or Enter opens the object in the card on
the right."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.modules.finder import api as finder
from diamante.qt.page import (
    MenuEntry,
    fit_columns,
    item_data,
    make_tree,
    mark,
    set_tree_menu,
    tree_item,
)
from diamante.qt.widgets import muted

LIMIT = 500
_PROBLEM = {"locked": "danger", "closed": "danger", "lockout": "warning", "disabled": "danger"}


def status_words(kind: str, status: str) -> str:
    if not status:
        return ""
    key = f"account.state.{status}" if kind == "account" else f"browser.dl.{status}"
    shown = t(key)
    return status if shown == key else shown


class ObjectBrowser(QWidget):
    def __init__(self, page: Any, kind: str, on_open: Callable[[str], None]) -> None:
        super().__init__()
        self.page, self.kind, self.on_open = page, kind, on_open
        self.entries: list[finder.DirEntry] = []
        self._listed = False  # the first listing was started
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.setMinimumWidth(270)
        row = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(t("browser.filter"))
        self.filter.setAccessibleName(t("browser.filter"))
        self.filter.setClearButtonEnabled(True)
        self.filter.returnPressed.connect(self.enter)
        row.addWidget(self.filter, 1)
        row.addWidget(page.primary(page.button("browser.list", self.list_objects)))
        box.addLayout(row)
        self.tree = make_tree(
            [t("browser.col.name"), t("browser.col.status"), t("browser.col.display")],
            multi=True,
            empty=t("browser.hint"),
        )
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        set_tree_menu(self.tree, self._menu)
        self.tree.setAccessibleName(t(f"browser.title.{kind}"))
        self.tree.itemClicked.connect(lambda item, _c: self._open(item))
        self.tree.itemActivated.connect(lambda item, _c: self._open(item))
        box.addWidget(self.tree, 1)
        self.count = muted("")
        self.count.setWordWrap(True)
        box.addWidget(self.count)

    def showEvent(self, event: Any) -> None:
        """The first time the page is shown the list fills by itself, as in a console
        (only when the password is saved: nothing is asked just for looking)."""
        super().showEvent(event)
        profile = getattr(self.page, "profile", None)
        if self._listed or profile is None or not profile.use_admin:
            return
        self._listed = True
        if secrets.has_password(profile.id):
            QTimer.singleShot(0, self.list_objects)

    def enter(self) -> None:
        """Enter in the box: a whole address opens its card, anything else lists."""
        text = self.filter.text().strip()
        if "@" in text and " " not in text and not text.startswith("@"):
            self.on_open(text)
        else:
            self.list_objects()

    def list_objects(self) -> None:
        self._listed = True
        text = self.filter.text().strip()
        kind = self.kind

        def work() -> list[finder.DirEntry]:
            try:
                query = finder.text_filter(text) if text else ""
                return list(
                    finder.search_directory(
                        self.page.client(), query, kinds=(kind,), max_results=LIMIT + 1
                    )
                )
            except Exception:
                self.page.drop_client()
                raise

        self.page.start(work, self.show_entries, text=t("browser.listing"))

    def show_entries(self, entries: list[finder.DirEntry]) -> None:
        more = len(entries) > LIMIT
        self.entries = sorted(entries[:LIMIT], key=lambda e: e.name.lower())
        self.tree.clear()
        for e in self.entries:
            item = tree_item((e.name, status_words(self.kind, e.status), e.display), e.name)
            self.tree.addTopLevelItem(mark(item, _PROBLEM.get(e.status)))
        fit_columns(self.tree, 200)
        self.tree.setColumnWidth(2, 60)  # the rest of the width: never a scroll bar
        key = "browser.count_more" if more else "browser.count"
        self.count.setText(t(key, count=len(self.entries)))

    def _open(self, item: Any) -> None:
        name = item_data(item)
        held = QApplication.keyboardModifiers()
        if held & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return  # choosing several rows (e.g. to compare them), not opening one
        if name:
            self.on_open(str(name))

    def selected(self) -> list[str]:
        return [str(item_data(i)) for i in self.tree.selectedItems() if item_data(i)]

    def _menu(self) -> list[MenuEntry]:
        """One row: what can be done with that object. Two to four rows: compare."""
        from diamante.qt.objects import object_entries

        app, names = self.page.app, self.selected()
        if not hasattr(app, "can_compare"):
            return []
        if len(names) == 1:
            return object_entries(app, self.kind, names[0])
        if 2 <= len(names) <= 4 and app.can_compare(self.kind):
            label = t("obj.compare_selected", n=len(names))
            return [(label, lambda: app.compare_objects(self.kind, names), False)]
        return []

    def select(self, name: str) -> None:
        """Highlight the open object when it is in the list."""
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if str(item_data(item)).lower() == name.lower():
                self.tree.setCurrentItem(item)
                return
