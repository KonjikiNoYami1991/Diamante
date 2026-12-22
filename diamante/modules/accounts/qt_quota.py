"""Unified quota tab of the account, domain and class of service cards: read only,
filled when the tab is opened, with what is still to be confirmed always in sight."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QTabWidget

from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.accounts.quota import Rows
from diamante.qt.card import AttributeTable
from diamante.qt.widgets import muted

Reader = Callable[[SoapClient, str], Rows]


class UnifiedQuotaTab(AttributeTable):
    """``page``: the module page (``start``, ``client``, ``busy``); ``tabs``: the tabs
    of the card this one belongs to."""

    def __init__(self, page: Any, tabs: QTabWidget, reader: Reader) -> None:
        super().__init__()
        self.page, self.tabs, self.reader = page, tabs, reader
        self.filter.hide()  # a few rows only
        self.tree.setAccessibleName(t("uquota.tab"))
        self.problem = muted("")
        self.problem.setWordWrap(True)
        self.problem.hide()
        self.layout().insertWidget(0, self.problem)
        note = muted(t("uquota.note"))
        note.setWordWrap(True)
        self.layout().addWidget(note)
        self.wanted = self.shown = ""  # ids: the open object, the one on show
        tabs.currentChanged.connect(lambda _i: self.load())

    def show_object(self, object_id: str) -> None:
        """Another object is open ("" = none): empty until the tab is looked at."""
        self.wanted, self.shown = object_id, ""
        self.set_rows([])
        self.problem.hide()
        QTimer.singleShot(0, self.load)

    def load(self) -> None:
        wanted = self.wanted
        if not wanted or self.shown == wanted or self.page.busy:
            return
        if self.tabs.currentWidget() is not self:
            return

        def work() -> tuple[Rows, str]:
            try:
                return self.reader(self.page.client(), wanted), ""
            except Exception as exc:  # shown in the tab: the rest of the card is fine
                return [], str(redact(str(exc)))

        def done(result: tuple[Rows, str]) -> None:
            if self.wanted != wanted:
                return
            rows, error = result
            self.shown = wanted
            self.set_rows(rows)
            self.problem.setText("⚠ " + t("uquota.error", detail=error) if error else "")
            self.problem.setVisible(bool(error))
            if error:
                self.page.status.set("warning", t("uquota.failed"))
            else:
                self.page.status.set("ok", t("uquota.loaded"))

        self.page.start(work, done, text=t("uquota.loading"), failed_key="queue.error")
