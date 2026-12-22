"""Mail queue page (Qt).

Browsing is read-only. Actions (hold / release / requeue / delete / flush) need the
profile's write mode, go through a confirmation dialog listing every message, support a
dry run and are recorded in the audit log (diamante.core.writes).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QSplitter, QVBoxLayout, QWidget

from diamante.core.i18n import t
from diamante.core.values import human_size
from diamante.core.writes import PlannedChange
from diamante.modules.health import api as health_api
from diamante.modules.queue import actions, api
from diamante.qt.page import (
    ModulePage,
    add_group,
    fit_columns,
    item_data,
    make_tree,
    set_tree_menu,
    tree_item,
)
from diamante.qt.widgets import bold

COLUMNS = ("id", "time", "size", "from", "to", "reason")


def fmt_time(dt: datetime | None) -> str:
    return dt.astimezone().strftime("%Y-%m-%d %H:%M") if dt else ""


class QueuePage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "queue.title")
        self.offset = 0
        self.page: api.QueuePage | None = None
        self.items: dict[str, api.QueueItem] = {}

        self.server = QComboBox()
        self.server.setMinimumWidth(220)
        self.server.setAccessibleName(t("queue.server").rstrip(":"))
        self.queue = QComboBox()
        for name in api.QUEUES:  # the words, with the Postfix name the server uses
            self.queue.addItem(t("queue.name", label=t(f"queue.kind.{name}"), name=name), name)
        self.queue.setAccessibleName(t("queue.queue").rstrip(":"))
        self.load_btn = self.primary(self.button("queue.load", self.load))
        self.scan_btn = self.button("queue.rescan", lambda: self.load(scan=True))
        self.state = QLabel(t("queue.press_load"))
        self.root.addLayout(
            self.row(
                self._label("queue.server", self.server),
                self.server,
                self._label("queue.queue", self.queue),
                self.queue,
                self.load_btn,
                self.scan_btn,
                self.state,
            )
        )

        self.filter_field = QComboBox()
        for name in api.FILTER_FIELDS:
            self.filter_field.addItem(t(f"queue.field.{name}"), name)
        self.filter_field.setAccessibleName(t("queue.filter").rstrip(":"))
        self.filter_value = QLineEdit()
        self.filter_value.setPlaceholderText(t("queue.filter_hint"))
        self.filter_value.setAccessibleName(t("queue.filter_hint"))
        self.filter_value.setMinimumWidth(260)
        self.filter_value.returnPressed.connect(self.load)
        self.root.addLayout(
            self.row(
                self._label("queue.filter", self.filter_field),
                self.filter_field,
                self.filter_value,
                self.button("queue.clear", self.clear_filter),
            )
        )

        split = QSplitter(Qt.Orientation.Horizontal)
        # Summary: the total, then each kind of summary (reasons, senders...) as a group
        summary_box = QWidget()
        summary_layout = QVBoxLayout(summary_box)
        summary_layout.setContentsMargins(0, 0, 0, 0)
        self.total_label = bold(QLabel(t("queue.total", total=0)))
        summary_layout.addWidget(self.total_label)
        self.summary = make_tree([t("queue.summary.item"), t("queue.summary.count")])
        self.summary.setRootIsDecorated(True)
        self.summary.setAccessibleName(t("queue.summary.title"))
        summary_layout.addWidget(self.summary, 1)
        self.tree = make_tree(
            [t(f"queue.col.{c}") for c in COLUMNS], multi=True, empty=t("queue.press_load")
        )
        self.tree.setAccessibleName(t("queue.title"))
        set_tree_menu(
            self.tree,
            lambda: (
                [
                    (t(f"queue.op.{op}"), lambda op=op: self.action(op), True)
                    for op in api.OPERATIONS
                ]
                if self.tree.selectedItems()
                else []
            ),
        )
        split.addWidget(summary_box)
        split.addWidget(self.tree)
        split.setSizes([280, 900])
        self.root.addWidget(split, 1)

        self.prev_btn = self.button("queue.prev", self.prev_page)
        self.next_btn = self.button("queue.next", self.next_page)
        self.page_label = QLabel("")

        self.action_btns = {}
        for op in api.OPERATIONS:
            btn = self.button(f"queue.op.{op}", lambda op=op: self.action(op))
            if op == "delete":
                self.danger(btn)
            self.action_btns[op] = btn
        self.flush_btn = self.button("queue.op.flush", self.flush)
        selected = QLabel(t("queue.on_selected"))
        actions = self.row(self.prev_btn, self.next_btn, self.page_label)
        actions.addWidget(selected)
        for btn in self.action_btns.values():
            actions.addWidget(btn)
        actions.addSpacing(16)
        actions.addWidget(self.flush_btn)  # the whole queue, not the selection
        self.root.addLayout(actions)
        self.root.addWidget(self.write_bar("queue.read_only_hint"))
        self.root.addWidget(self.status)
        self.update_paging()

    def _label(self, key: str, buddy: Any) -> QLabel:
        lab = QLabel(t(key))
        lab.setBuddy(buddy)
        return lab

    def set_busy(self, busy: bool, text: str = "") -> None:
        super().set_busy(busy, text)
        if not busy:
            self.update_paging()

    def filters(self) -> dict[str, list[str]]:
        value = self.filter_value.text().strip()
        return {self.filter_field.currentData(): [value]} if value else {}

    def clear_filter(self) -> None:
        self.filter_value.clear()
        self.load()

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.queue"), self.load)]

    # -- loading -----------------------------------------------------------------
    def load(self, *, scan: bool = False, keep_offset: bool = False) -> None:
        if self.busy or self.profile is None:
            return
        if not keep_offset:
            self.offset = 0
        server, queue = self.server.currentText(), self.queue.currentData()
        filters, offset = self.filters(), self.offset

        def work() -> tuple[list[str], api.QueuePage | None]:
            try:
                client = self.client()
                servers = health_api.server_names(client, "mta")
                target = server if server in servers else (servers[0] if servers else "")
                if not target:
                    return servers, None
                page = api.get_queue(
                    client, target, queue, offset=offset, filters=filters, scan=scan
                )
            except Exception:
                self.drop_client()
                raise
            return servers, page

        self.state.setText(t("queue.loading"))
        self.start(work, self.loaded, text=t("queue.loading"), failed_key="queue.error")

    def loaded(self, result: tuple[list[str], api.QueuePage | None]) -> None:
        servers, page = result
        current = self.server.currentText()
        self.server.blockSignals(True)
        self.server.clear()
        self.server.addItems(servers)
        self.server.blockSignals(False)
        if page is None:
            self.state.setText(t("queue.no_mta"))
            return
        self.server.setCurrentText(page.server or current)
        self.page = page
        self.items = {i.id: i for i in page.items}
        self.tree.clear()
        for item in page.items:
            self.tree.addTopLevelItem(
                tree_item(
                    (
                        item.id,
                        fmt_time(item.time),
                        human_size(item.size),
                        item.sender,
                        item.recipients,
                        item.reason,
                    ),
                    item.id,
                )
            )
        fit_columns(self.tree)
        self.show_summary(page)
        if page.scanning:
            self.state.setText(t("queue.scanning"))
        else:
            self.state.setText(
                t(
                    "queue.updated",
                    time=datetime.now().strftime("%H:%M:%S"),
                    scan=fmt_time(page.scan_time) or "-",
                )
            )
        self.update_paging()

    def show_summary(self, page: api.QueuePage) -> None:
        self.total_label.setText(t("queue.total", total=page.total))
        self.summary.clear()
        for kind, entries in sorted(page.summaries.items()):
            add_group(
                self.summary,
                t("queue.summary." + kind),
                (([e.text, e.count], None, None) for e in entries[:10]),
            )
        self.summary.resizeColumnToContents(0)

    # -- paging ------------------------------------------------------------------
    def update_paging(self) -> None:
        page = self.page
        if page is None or not page.items:
            self.page_label.setText("")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            return
        first, last = page.offset + 1, page.offset + len(page.items)
        self.page_label.setText(t("queue.range", first=first, last=last, total=page.total))
        self.prev_btn.setEnabled(page.offset > 0 and not self.busy)
        self.next_btn.setEnabled(page.more and not self.busy)

    def prev_page(self) -> None:
        self.offset = max(0, self.offset - api.DEFAULT_LIMIT)
        self.load(keep_offset=True)

    def next_page(self) -> None:
        if self.page is not None:
            self.offset = self.page.offset + len(self.page.items)
            self.load(keep_offset=True)

    # -- actions -----------------------------------------------------------------
    def selected_ids(self) -> list[str]:
        return [str(item_data(i)) for i in self.tree.selectedItems()]

    def action(self, op: str) -> None:
        ids = self.selected_ids()
        if not ids or self.page is None:
            self.status.set("warning", t("queue.select_first"))
            return
        page = self.page
        change = self.guard(
            lambda: actions.plan_action(page.server, page.queue, op, ids, self.items)
        )
        if change is not None:
            self.run_change(change)

    def flush(self) -> None:
        server = self.server.currentText()
        if not server:
            self.status.set("warning", t("queue.press_load"))
            return
        self.run_change(actions.plan_flush(server))

    def run_change(self, change: PlannedChange) -> None:
        profile = self.profile

        def work(dry_run: bool) -> str:
            client = None if dry_run else self.client()
            return actions.run_action(client, profile, change, dry_run=dry_run)

        def done(result: str, dry_run: bool) -> None:
            self.status.set("ok", t(f"write.result.{result}"))
            if not dry_run:
                self.load(scan=True, keep_offset=True)  # the cached scan is stale

        self.confirm_and_run(change, work, done)
