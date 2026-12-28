"""Mailbox page (Qt): folders | messages | preview, search, export.

A user profile opens its own mailbox. An admin profile opens another account's mailbox
only after a confirmation; the delegated session is recorded in the audit log and needs
write mode. Nothing here changes the mailbox (messages are never marked as read).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QLabel, QLineEdit, QSplitter, QWidget

from diamante.core.i18n import t, tr
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.values import human_size
from diamante.modules.mailbox import MODULE_ID, access, api, default_export_folder, export, mime
from diamante.qt import confirm
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    fit_columns,
    item_data,
    make_tree,
    set_tree_menu,
    tree_item,
)
from diamante.qt.widgets import ReadOnlyText, StatusLabel

log = logging.getLogger(__name__)

PAGE_SIZE = 100
COLUMNS = ("date", "from", "subject", "size", "att")
KIND = "mailbox"


def preview_lines(parsed: mime.ParsedMessage) -> list[str]:
    lines = [f"{k}: {v}" for k, v in parsed.headers.items() if v]
    if parsed.attachments:
        lines.append("")
        for a in parsed.attachments:
            extra = (
                f"  ({t('mbx.extracted_from', name=a.extracted_from)})" if a.extracted_from else ""
            )
            lines.append(f"[{a.filename}]  {a.content_type}  {human_size(a.size)}{extra}")
            if a.note:
                lines.append(f"    {a.note}")
    return [*lines, "", parsed.text]


class MailboxPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "mbx.title")
        self.session: SoapClient | None = None
        self.account = ""
        self.folders: dict[str, api.Folder] = {}
        self.messages: dict[str, api.MessageSummary] = {}
        self.query = ""
        self.offset = 0
        self.more = False
        self.delegated = bool(self.profile and self.profile.use_admin)

        self.account_entry = QLineEdit()
        self.account_entry.setPlaceholderText("user@example.org")
        self.account_entry.setMinimumWidth(300)
        self.account_entry.setAccessibleName(t("mbx.account").rstrip(":"))
        self.account_entry.returnPressed.connect(lambda: self.open())
        if self.profile and not self.delegated:
            self.account_entry.setText(self.profile.username)
            self.account_entry.setEnabled(False)
        label = QLabel(t("mbx.account"))
        label.setBuddy(self.account_entry)
        self.open_btn = self.primary(self.button("mbx.open", lambda: self.open()))
        self.close_btn = self.button("mbx.close", self.close_mailbox)
        widgets: list[QWidget] = [label, self.account_entry, self.open_btn, self.close_btn]
        if self.delegated and not self.writable:
            # why Open is refused, short; the full explanation in the tooltip
            hint = StatusLabel()
            hint.set("warning", t("mbx.read_only_short"))
            hint.setWordWrap(False)
            hint.setToolTip(t("mbx.read_only_hint"))
            hint.setAccessibleDescription(t("mbx.read_only_hint"))
            widgets.append(hint)
            self.write_hint = hint
        self.root.addLayout(self.row(*widgets))

        self.query_entry = QLineEdit()
        self.query_entry.setPlaceholderText(t("mbx.query_hint"))
        self.query_entry.setAccessibleName(t("mbx.query_hint"))
        self.query_entry.setMinimumWidth(360)
        self.query_entry.setClearButtonEnabled(True)
        self.query_entry.returnPressed.connect(lambda: self.search())
        self.search_btn = self.button("mbx.search", lambda: self.search())
        self.prev_btn = self.button("queue.prev", lambda: self.page(-1))
        self.next_btn = self.button("queue.next", lambda: self.page(1))
        self.export_btn = self.button("mbx.export_selected", self.export_selected)
        self.root.addLayout(
            self.row(
                self.query_entry, self.search_btn, self.prev_btn, self.next_btn, self.export_btn
            )
        )

        outer = QSplitter(Qt.Orientation.Horizontal)
        self.folder_tree = make_tree([t("mbx.folders"), "#"])
        self.folder_tree.setRootIsDecorated(True)
        self.folder_tree.setAccessibleName(t("mbx.folders"))
        self.folder_tree.itemSelectionChanged.connect(self.folder_selected)
        outer.addWidget(self.folder_tree)
        inner = QSplitter(Qt.Orientation.Vertical)
        self.tree = make_tree([t(f"mbx.col.{c}") for c in COLUMNS], multi=True)
        self.tree.setAccessibleName(t("mbx.messages"))
        self.tree.itemSelectionChanged.connect(self.message_selected)
        set_tree_menu(self.tree, self._message_menu)
        inner.addWidget(self.tree)
        self.preview = ReadOnlyText(wrap=True)
        self.preview.setAccessibleName(t("mbx.preview"))
        self.preview.setPlaceholderText(t("mbx.hint"))
        inner.addWidget(self.preview)
        inner.setSizes([320, 260])
        outer.addWidget(inner)
        outer.setSizes([240, 900])
        self.root.addWidget(outer, 1)
        self.root.addWidget(self.status)
        if hasattr(app, "register_opener") and self.delegated:
            app.register_opener(KIND, MODULE_ID, self.open)
        self.update_buttons()

    # -- plumbing ----------------------------------------------------------------
    def update_buttons(self) -> None:
        opened = self.session is not None and not self.busy
        self.open_btn.setEnabled(not self.busy)
        self.close_btn.setEnabled(opened)
        self.search_btn.setEnabled(opened)
        self.query_entry.setEnabled(self.session is not None)  # keeps focus while loading
        self.prev_btn.setEnabled(opened and self.offset > 0)
        self.next_btn.setEnabled(opened and self.more)
        self.export_btn.setEnabled(opened and bool(self.tree.selectedItems()))

    def set_busy(self, busy: bool, text: str = "") -> None:
        super().set_busy(busy, text)
        self.update_buttons()

    def _message_menu(self) -> list[MenuEntry]:
        if not self.tree.selectedItems() or self.session is None:
            return []
        return [(t("mbx.export_selected"), self.export_selected, False)]

    def fail_session(self) -> None:
        self.drop_client()
        self.session = None

    def _end_session(self) -> None:
        """Forget the delegated token (the user profile's own login stays for reuse)."""
        session, self.session = self.session, None
        close = getattr(session, "close", None)
        if session is not None and session is not self._client and callable(close):
            try:
                close()
            except Exception as exc:  # closing the window or the mailbox never fails on it
                log.debug("Mailbox session not closed cleanly: %s", redact(str(exc)))

    def close_mailbox(self) -> None:
        """Close the open mailbox: the delegated session ends here and the folders,
        messages and preview are emptied. Nothing changes on the server."""
        if self.busy or self.session is None:
            return
        account = self.account
        self._end_session()
        self.account = ""
        self.folders, self.messages = {}, {}
        self.query, self.offset, self.more = "", 0, False
        self.folder_tree.clear()
        self.tree.clear()
        self.query_entry.clear()
        self.preview.clear()
        if self.delegated:
            self.account_entry.clear()
            if self.profile is not None:
                self.log(f"[{self.profile.name}] {t('mbx.closed_log', account=account)}")
        self.status.set("info", t("mbx.closed", account=account))
        self.update_buttons()

    def shutdown(self) -> None:
        self._end_session()

    # -- open --------------------------------------------------------------------
    def open(self, account: str | None = None) -> None:
        if self.busy or self.profile is None:
            return
        if account:
            self.account_entry.setText(account)
        account = self.account_entry.text().strip()
        if not account:
            self.status.set("warning", t("mbx.account_needed"))
            return
        if self.delegated:
            if not self.profile.write_mode_enabled:
                self.status.set("warning", t("mbx.write_mode_needed", name=self.profile.name))
                return
            change = access.access_change(account, t("mbp.purpose.browse"))
            if not confirm.ask_confirmation(self, change, dry_run=False):
                return
        profile = self.profile
        old = self.session

        def work() -> tuple[SoapClient, list[api.Folder]]:
            try:
                if old is not None and old is not self._client:
                    old.close()
                session = access.open_mailbox(
                    self.client(), profile, account, purpose=t("mbp.purpose.browse")
                )
                return session, api.get_folders(session)
            except Exception:
                self.fail_session()
                raise

        def done(result: tuple[SoapClient, list[api.Folder]]) -> None:
            self.session, folders = result
            self.account = account
            self.show_folders(folders)
            self.status.set("ok", t("mbx.opened", account=account))
            if self.delegated:
                self.log(
                    tr("[{name}] delegated access: {account}", name=profile.name, account=account)
                )
                if hasattr(self.app, "remember"):
                    self.app.remember(KIND, account)
            self.update_buttons()

        self.start(work, done, text=t("queue.loading"), failed_key="queue.error")

    def show_folders(self, folders: list[api.Folder]) -> None:
        self.folders = {f.id: f for f in folders if f.is_mail}
        self.folder_tree.clear()
        items: dict[str, Any] = {}
        for f in self.folders.values():
            item = tree_item((f.name, f.count), f.id)
            parent = items.get(f.parent)
            if parent is not None:
                parent.addChild(item)
            else:
                self.folder_tree.addTopLevelItem(item)
            items[f.id] = item
        for f_id, item in items.items():
            item.setExpanded(self.folders[f_id].depth == 0)
        self.folder_tree.resizeColumnToContents(0)

    # -- search ------------------------------------------------------------------
    def selected_folder(self) -> str | None:
        items = self.folder_tree.selectedItems()
        folder = self.folders.get(str(item_data(items[0]))) if items else None
        return folder.path if folder else None

    def folder_selected(self) -> None:
        path = self.selected_folder()
        if path is not None and self.session is not None:
            self.search(folder_path=path)

    def search(self, folder_path: str | None = None) -> None:
        if folder_path is None:
            folder_path = self.selected_folder()
        self.query = api.build_query(self.query_entry.text(), folder_path)
        self.offset = 0
        self.load()

    def page(self, step: int) -> None:
        self.offset = max(0, self.offset + step * PAGE_SIZE)
        self.load()

    def load(self) -> None:
        session = self.session
        if self.busy or session is None:
            return
        query, offset = self.query, self.offset
        self.start(
            lambda: api.search(session, query, limit=PAGE_SIZE, offset=offset),
            self.loaded,
            text=t("queue.loading"),
            failed_key="queue.error",
        )

    def loaded(self, result: tuple[list[api.MessageSummary], bool]) -> None:
        messages, self.more = result
        self.messages = {m.id: m for m in messages}
        self.tree.clear()
        for m in messages:
            when = m.date.strftime("%Y-%m-%d %H:%M") if m.date else ""
            values = (
                when,
                m.sender,
                m.subject,
                human_size(m.size),
                "@" if m.has_attachment else "",
            )
            self.tree.addTopLevelItem(tree_item(values, m.id))
        fit_columns(self.tree)
        first, last = self.offset + 1, self.offset + len(messages)
        self.status.set("info", t("mbx.shown", first=first if messages else 0, last=last))
        self.update_buttons()

    # -- preview -----------------------------------------------------------------
    def selected_ids(self) -> list[str]:
        return [str(item_data(i)) for i in self.tree.selectedItems()]

    def message_selected(self) -> None:
        self.update_buttons()
        ids = self.selected_ids()
        session = self.session
        if self.busy or session is None or len(ids) != 1:
            return
        msg_id = ids[0]
        self.start(
            lambda: mime.parse(api.get_raw(session, msg_id)),
            lambda parsed: self.preview.set_lines(preview_lines(parsed)),
            text=t("queue.loading"),
            failed_key="queue.error",
        )

    # -- export ------------------------------------------------------------------
    def export_selected(self) -> None:
        if self.busy or self.session is None or not self.selected_ids():
            return
        default = default_export_folder()
        chosen = QFileDialog.getExistingDirectory(
            self, t("mbx.export_selected"), str(default.parent)
        )
        if chosen:
            self.export_to(Path(chosen))

    def export_to(self, folder: Path) -> None:
        session, ids = self.session, self.selected_ids()
        if session is None or not ids:
            return
        profile, account = self.profile, self.account

        def work() -> tuple[int, list[str]]:
            errors: list[str] = []
            for msg_id in ids:
                try:
                    raw = api.get_raw(session, msg_id)
                    export.export_message(raw, folder, msg_id, account=account)
                except (OSError, ValueError) as exc:
                    errors.append(f"{msg_id}: {exc}")
                except Exception as exc:  # reported per message, the others go on
                    errors.append(f"{msg_id}: {redact(str(exc))}")
            label = "ok" if not errors else f"error: {len(errors)} failed"
            access.record_export(profile, account, folder.resolve(), ids, label)
            return len(ids) - len(errors), errors

        def done(result: tuple[int, list[str]]) -> None:
            ok, errors = result
            if errors:
                self.preview.set_lines([t("mbx.some_failed", count=len(errors)), *errors])
                self.status.set("warning", t("mbx.exported", count=ok, folder=str(folder)))
            else:
                self.status.set("ok", t("mbx.exported", count=ok, folder=str(folder)))

        self.start(
            work,
            done,
            text=t("mbx.exporting", count=len(ids), folder=str(folder)),
            failed_key="queue.error",
        )
