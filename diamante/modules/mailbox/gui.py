"""Mailbox tab (CustomTkinter): folders, search, message preview, export.

A user profile opens its own mailbox. An admin profile opens another account's mailbox
only after a confirmation; the delegated session is recorded in the audit log and needs
write mode. Nothing here changes the mailbox (messages are never marked as read).
"""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.gui import themes
from diamante.gui.confirm import ask_confirmation
from diamante.gui.util import run_in_background
from diamante.modules.mailbox import access, api, default_export_folder, export, mime
from diamante.modules.queue.gui import _style_tree

PAGE = 100
COLUMNS = (("date", 130), ("from", 220), ("subject", 420), ("size", 80), ("att", 40))


def _text(box: ctk.CTkTextbox, lines: list[str]) -> None:
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("end", "\n".join(lines))
    box.configure(state="disabled")


def _size(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def preview_lines(parsed: mime.ParsedMessage) -> list[str]:
    lines = [f"{k}: {v}" for k, v in parsed.headers.items() if v]
    if parsed.attachments:
        lines.append("")
        for a in parsed.attachments:
            extra = (
                f"  ({t('mbx.extracted_from', name=a.extracted_from)})" if a.extracted_from else ""
            )
            lines.append(f"[{a.filename}]  {a.content_type}  {_size(a.size)}{extra}")
            if a.note:
                lines.append(f"    {a.note}")
    return [*lines, "", parsed.text]


class MailboxTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._client: SoapClient | None = None
        self._session: SoapClient | None = None
        self._busy = False
        self.account = ""
        self.folders: dict[str, api.Folder] = {}
        self.messages: dict[str, api.MessageSummary] = {}
        self.query = ""
        self.offset = 0
        self.more = False
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=1)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(bar, text=t("mbx.account")).pack(side="left")
        self.account_entry = ctk.CTkEntry(bar, width=300, placeholder_text="user@example.org")
        self.account_entry.pack(side="left", padx=6)
        self.delegated = bool(self.profile and self.profile.use_admin)
        if self.profile and not self.delegated:
            self.account_entry.insert(0, self.profile.username)
            self.account_entry.configure(state="disabled")
        self.account_entry.bind("<Return>", lambda _e: self.open())
        self.open_btn = ctk.CTkButton(bar, text=t("mbx.open"), width=100, command=self.open)
        self.open_btn.pack(side="left")
        self.status = ctk.CTkLabel(bar, text="")
        self.status.pack(side="left", padx=8)
        if self.delegated and not (self.profile and self.profile.write_mode_enabled):
            self.status.configure(text=t("mbx.read_only_hint"), text_color=themes.WARNING)

        search = ctk.CTkFrame(self, fg_color="transparent")
        search.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self.query_entry = ctk.CTkEntry(search, width=360, placeholder_text=t("mbx.query_hint"))
        self.query_entry.pack(side="left")
        self.query_entry.bind("<Return>", lambda _e: self.search())
        self.search_btn = ctk.CTkButton(search, text=t("mbx.search"), width=90, command=self.search)
        self.search_btn.pack(side="left", padx=6)
        self.prev_btn = ctk.CTkButton(search, text="<", width=36, command=lambda: self._page(-1))
        self.next_btn = ctk.CTkButton(search, text=">", width=36, command=lambda: self._page(1))
        self.prev_btn.pack(side="left")
        self.next_btn.pack(side="left", padx=(4, 12))
        self.export_btn = ctk.CTkButton(
            search, text=t("mbx.export_selected"), command=self.export_selected
        )
        self.export_btn.pack(side="left")
        self.buttons = [
            self.open_btn,
            self.search_btn,
            self.prev_btn,
            self.next_btn,
            self.export_btn,
        ]

        _style_tree(self)
        self.folder_tree = ttk.Treeview(self, columns=("n",), selectmode="browse")
        self.folder_tree.heading("#0", text=t("mbx.folders"))
        self.folder_tree.heading("n", text="#")
        self.folder_tree.column("#0", width=220)
        self.folder_tree.column("n", width=60, anchor="e")
        self.folder_tree.grid(row=2, column=0, sticky="nsew", padx=(0, 6))
        self.folder_tree.bind("<<TreeviewSelect>>", lambda _e: self._folder_selected())

        holder = ctk.CTkFrame(self, fg_color="transparent")
        holder.grid(row=2, column=1, sticky="nsew")
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            holder, columns=[c for c, _ in COLUMNS], show="headings", selectmode="extended"
        )
        for col, width in COLUMNS:
            self.tree.heading(col, text=t(f"mbx.col.{col}"))
            self.tree.column(col, width=width, stretch=col == "subject")
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._message_selected())

        self.preview = ctk.CTkTextbox(self, height=220, wrap="word")
        self.preview.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        _text(self.preview, [t("mbx.hint")])
        self._update_buttons()

    # -- plumbing ---------------------------------------------------------------
    def _update_buttons(self) -> None:
        opened = self._session is not None
        states = {
            self.open_btn: True,
            self.search_btn: opened,
            self.prev_btn: opened and self.offset > 0,
            self.next_btn: opened and self.more,
            self.export_btn: opened and bool(self.tree.selection()),
        }
        for b, enabled in states.items():
            b.configure(state="normal" if enabled and not self._busy else "disabled")

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self._busy = busy
        self._update_buttons()
        if text:
            self.status.configure(text=text, text_color=("gray10", "gray90"))

    def _error(self, error: BaseException) -> None:
        if not isinstance(error, ValueError):
            self._client = None
            self._session = None
        self._set_busy(False, t("queue.error", detail=str(redact(str(error)))))

    def _get_client(self) -> SoapClient:
        """Only used from the single worker thread."""
        if self._client is None:
            profile = self.profile
            self._client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            self._client.login()
        return self._client

    # -- open ---------------------------------------------------------------------
    def open(self) -> None:
        if self._busy or self.profile is None:
            return
        account = self.account_entry.get().strip()
        if not account:
            self.status.configure(text=t("mbx.account_needed"))
            return
        if self.delegated:
            if not self.profile.write_mode_enabled:
                self.status.configure(text=t("mbx.write_mode_needed", name=self.profile.name))
                return
            change = access.access_change(account, "browse and export")
            if not ask_confirmation(self, change, dry_run=False):
                return
        profile = self.profile
        self._set_busy(True, t("queue.loading"))

        def work() -> tuple[SoapClient, list[api.Folder]]:
            if self._session is not None and self._session is not self._client:
                self._session.close()
            client = self._get_client()
            session = access.open_mailbox(client, profile, account, purpose="browse and export")
            return session, api.get_folders(session)

        def done(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._error(error)
                return
            self._session, folders = result
            self.account = account
            self.folders = {f.id: f for f in folders if f.is_mail}
            self.folder_tree.delete(*self.folder_tree.get_children())
            for f in self.folders.values():
                parent = f.parent if f.parent in self.folders else ""
                self.folder_tree.insert(
                    parent, "end", iid=f.id, text=f.name, values=(f.count,), open=f.depth == 0
                )
            self._set_busy(False, t("mbx.opened", account=account))
            if hasattr(self.app, "log_line") and self.delegated:
                self.app.log_line(f"[{profile.name}] delegated access: {account}")

        run_in_background(self, work, done)

    # -- search -------------------------------------------------------------------
    def _folder_selected(self) -> None:
        sel = self.folder_tree.selection()
        if sel and sel[0] in self.folders:
            self.search(folder_path=self.folders[sel[0]].path)

    def search(self, folder_path: str | None = None) -> None:
        if folder_path is None:
            sel = self.folder_tree.selection()
            folder_path = self.folders[sel[0]].path if sel and sel[0] in self.folders else None
        self.query = api.build_query(self.query_entry.get(), folder_path)
        self.offset = 0
        self._load()

    def _page(self, step: int) -> None:
        self.offset = max(0, self.offset + step * PAGE)
        self._load()

    def _load(self) -> None:
        session = self._session
        if self._busy or session is None:
            return
        query, offset = self.query, self.offset
        self._set_busy(True, t("queue.loading"))

        def work() -> tuple[list[api.MessageSummary], bool]:
            return api.search(session, query, limit=PAGE, offset=offset)

        run_in_background(self, work, self._loaded)

    def _loaded(self, result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        if error is not None:
            self._error(error)
            return
        messages, self.more = result
        self.messages = {m.id: m for m in messages}
        self.tree.delete(*self.tree.get_children())
        for m in messages:
            date = m.date.strftime("%Y-%m-%d %H:%M") if m.date else ""
            values = (date, m.sender, m.subject, _size(m.size), "@" if m.has_attachment else "")
            self.tree.insert("", "end", iid=m.id, values=values)
        first, last = self.offset + 1, self.offset + len(messages)
        self._set_busy(False, t("mbx.shown", first=first if messages else 0, last=last))

    # -- preview --------------------------------------------------------------------
    def _message_selected(self) -> None:
        self._update_buttons()
        sel = self.tree.selection()
        session = self._session
        if self._busy or session is None or len(sel) != 1:
            return
        msg_id = sel[0]
        self._set_busy(True, t("queue.loading"))

        def work() -> mime.ParsedMessage:
            return mime.parse(api.get_raw(session, msg_id))

        def done(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._error(error)
                return
            _text(self.preview, preview_lines(result))
            self._set_busy(False, msg_id)

        run_in_background(self, work, done)

    # -- export ----------------------------------------------------------------------
    def export_selected(self) -> None:
        session = self._session
        ids = list(self.tree.selection())
        if self._busy or session is None or not ids:
            return
        default = default_export_folder()
        chosen = filedialog.askdirectory(parent=self, initialdir=str(default.parent))
        if not chosen:
            return
        folder, profile, account = Path(chosen), self.profile, self.account
        self._set_busy(True, t("mbx.exporting", count=len(ids), folder=folder))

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

        def done(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._error(error)
                return
            ok, errors = result
            if errors:
                _text(self.preview, [t("mbx.some_failed", count=len(errors)), *errors])
            self._set_busy(False, t("mbx.exported", count=ok, folder=folder))

        run_in_background(self, work, done)
