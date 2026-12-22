"""The list on the left of an object page (accounts, distribution lists): a filter,
"List" and the objects found (SearchDirectory through ``finder.api``), with name,
status in words and display name. A click or Enter opens the object in the card on
the right."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from diamante.core.i18n import t
from diamante.modules.finder import api as finder
from diamante.qt.page import fit_columns, item_data, make_tree, mark, tree_item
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
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(t("browser.filter"))
        self.filter.setAccessibleName(t("browser.filter"))
        self.filter.setClearButtonEnabled(True)
        self.filter.returnPressed.connect(self.list_objects)
        row.addWidget(self.filter, 1)
        row.addWidget(page.primary(page.button("browser.list", self.list_objects)))
        box.addLayout(row)
        self.tree = make_tree(
            [t("browser.col.name"), t("browser.col.status"), t("browser.col.display")],
            empty=t("browser.hint"),
        )
        self.tree.setAccessibleName(t(f"browser.title.{kind}"))
        self.tree.itemClicked.connect(lambda item, _c: self._open(item))
        self.tree.itemActivated.connect(lambda item, _c: self._open(item))
        box.addWidget(self.tree, 1)
        self.count = muted("")
        self.count.setWordWrap(True)
        box.addWidget(self.count)

    def list_objects(self) -> None:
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
        fit_columns(self.tree)
        key = "browser.count_more" if more else "browser.count"
        self.count.setText(t(key, count=len(self.entries)))

    def _open(self, item: Any) -> None:
        name = item_data(item)
        if name:
            self.on_open(str(name))

    def select(self, name: str) -> None:
        """Highlight the open object when it is in the list."""
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if str(item_data(item)).lower() == name.lower():
                self.tree.setCurrentItem(item)
                return
