"""Mail queue tab (CustomTkinter + ttk.Treeview).

Browsing is read-only. Actions (hold / release / requeue / delete / flush) need the
profile's write mode, go through a confirmation dialog listing every message, support a
dry run and are recorded in the audit log (diamante.core.writes).
"""

from __future__ import annotations

from datetime import datetime
from tkinter import ttk
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.writes import PlannedChange
from diamante.gui import themes
from diamante.gui.confirm import ask_confirmation
from diamante.gui.util import run_in_background
from diamante.modules.health import api as health_api
from diamante.modules.queue import actions, api

COLUMNS = (
    ("id", 120),
    ("time", 120),
    ("size", 70),
    ("from", 200),
    ("to", 220),
    ("reason", 320),
)


def _fmt_time(dt: datetime | None) -> str:
    return dt.astimezone().strftime("%Y-%m-%d %H:%M") if dt else ""


def _style_tree(widget: Any) -> None:
    """Match the ttk table to the light/dark appearance of CustomTkinter."""
    style = ttk.Style(widget)
    if ctk.get_appearance_mode() == "Dark":
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background="#2B2B2B",
            fieldbackground="#2B2B2B",
            foreground="#DCE4EE",
            bordercolor="#3A3A3A",
        )
        style.configure("Treeview.Heading", background="#3A3A3A", foreground="#DCE4EE")
        style.map("Treeview", background=[("selected", "#1F538D")])


class QueueTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._client: SoapClient | None = None
        self._busy = False
        self.offset = 0
        self.page: api.QueuePage | None = None
        self.items: dict[str, api.QueueItem] = {}
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # -- selection bar ----------------------------------------------------
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        ctk.CTkLabel(bar, text=t("queue.server")).pack(side="left")
        self.server = ctk.StringVar(value="")
        self.server_menu = ctk.CTkOptionMenu(bar, values=[""], variable=self.server, width=220)
        self.server_menu.pack(side="left", padx=(4, 12))
        ctk.CTkLabel(bar, text=t("queue.queue")).pack(side="left")
        self.queue = ctk.StringVar(value=api.QUEUES[0])
        ctk.CTkOptionMenu(bar, values=list(api.QUEUES), variable=self.queue, width=120).pack(
            side="left", padx=(4, 12)
        )
        self.load_btn = ctk.CTkButton(bar, text=t("queue.load"), width=90, command=self.load)
        self.load_btn.pack(side="left")
        self.scan_btn = ctk.CTkButton(
            bar, text=t("queue.rescan"), width=90, command=lambda: self.load(scan=True)
        )
        self.scan_btn.pack(side="left", padx=6)
        self.state_label = ctk.CTkLabel(bar, text=t("queue.press_load"))
        self.state_label.pack(side="left", padx=8)

        # -- filter bar -------------------------------------------------------
        fbar = ctk.CTkFrame(self, fg_color="transparent")
        fbar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        ctk.CTkLabel(fbar, text=t("queue.filter")).pack(side="left")
        self.filter_field = ctk.StringVar(value=api.FILTER_FIELDS[0])
        ctk.CTkOptionMenu(
            fbar, values=list(api.FILTER_FIELDS), variable=self.filter_field, width=120
        ).pack(side="left", padx=4)
        self.filter_value = ctk.CTkEntry(fbar, width=260, placeholder_text=t("queue.filter_hint"))
        self.filter_value.pack(side="left", padx=4)
        self.filter_value.bind("<Return>", lambda _e: self.load())
        ctk.CTkButton(fbar, text=t("queue.clear"), width=70, command=self._clear_filter).pack(
            side="left", padx=4
        )

        # -- summary + items --------------------------------------------------
        self.summary = ctk.CTkTextbox(self, width=280, wrap="word")
        self.summary.grid(row=2, column=0, sticky="nsew", padx=(0, 6))
        self.summary.configure(state="disabled")
        holder = ctk.CTkFrame(self)
        holder.grid(row=2, column=1, sticky="nsew")
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        _style_tree(self)
        self.tree = ttk.Treeview(
            holder, columns=[c for c, _ in COLUMNS], show="headings", selectmode="extended"
        )
        for col, width in COLUMNS:
            self.tree.heading(col, text=t(f"queue.col.{col}"))
            self.tree.column(col, width=width, stretch=col in ("to", "reason"))
        scroll_y = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        scroll_x = ttk.Scrollbar(holder, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")

        # -- paging -------------------------------------------------------------
        pbar = ctk.CTkFrame(self, fg_color="transparent")
        pbar.grid(row=3, column=0, columnspan=2, sticky="ew", pady=4)
        self.prev_btn = ctk.CTkButton(pbar, text="<", width=40, command=self._prev)
        self.prev_btn.pack(side="left")
        self.next_btn = ctk.CTkButton(pbar, text=">", width=40, command=self._next)
        self.next_btn.pack(side="left", padx=6)
        self.page_label = ctk.CTkLabel(pbar, text="")
        self.page_label.pack(side="left", padx=6)

        # -- actions ------------------------------------------------------------
        abar = ctk.CTkFrame(self, fg_color="transparent")
        abar.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        writable = bool(self.profile and self.profile.write_mode_enabled)
        self.dry_run = ctk.BooleanVar(value=not writable)
        ctk.CTkSwitch(
            abar,
            text=t("write.dry_run"),
            variable=self.dry_run,
            onvalue=True,
            offvalue=False,
            state="normal" if writable else "disabled",
        ).pack(side="left")
        self.action_btns = []
        for op in api.OPERATIONS:
            btn = ctk.CTkButton(
                abar,
                text=t(f"queue.op.{op}"),
                width=90,
                fg_color=themes.DANGER if op == "delete" else None,
                command=lambda op=op: self._action(op),
            )
            btn.pack(side="left", padx=4)
            self.action_btns.append(btn)
        self.flush_btn = ctk.CTkButton(
            abar, text=t("queue.op.flush"), width=90, command=self._flush
        )
        self.flush_btn.pack(side="left", padx=(16, 4))
        if not writable:
            ctk.CTkLabel(abar, text=t("queue.read_only_hint"), text_color=themes.WARNING).pack(
                side="left", padx=8
            )
        self._update_paging()

    # -- worker helpers ----------------------------------------------------------
    def _get_client(self) -> SoapClient:
        """Called only from the (single) worker thread; one login reused by the tab."""
        if self._client is None:
            profile = self.profile
            self._client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            self._client.login()
        return self._client

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        for w in (self.load_btn, self.scan_btn, self.flush_btn, *self.action_btns):
            w.configure(state=state)
        if text:
            self.state_label.configure(text=text)
        if not busy:
            self._update_paging()

    def _filters(self) -> dict[str, list[str]]:
        value = self.filter_value.get().strip()
        return {self.filter_field.get(): [value]} if value else {}

    def _clear_filter(self) -> None:
        self.filter_value.delete(0, "end")
        self.load()

    # -- loading -------------------------------------------------------------
    def load(self, *, scan: bool = False, keep_offset: bool = False) -> None:
        if self._busy or self.profile is None:
            return
        if not keep_offset:
            self.offset = 0
        server, queue, filters, offset = (
            self.server.get(),
            self.queue.get(),
            self._filters(),
            self.offset,
        )
        self._set_busy(True, t("queue.loading"))

        def work() -> tuple[list[str], api.QueuePage | None]:
            client = self._get_client()
            servers = health_api.server_names(client, "mta")
            target = server if server in servers else (servers[0] if servers else "")
            if not target:
                return servers, None
            page = api.get_queue(client, target, queue, offset=offset, filters=filters, scan=scan)
            return servers, page

        run_in_background(self, work, self._loaded)

    def _loaded(self, result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        if error is not None:
            self._client = None  # next load logs in again
            self._set_busy(False, t("queue.error", detail=str(redact(str(error)))))
            return
        servers, page = result
        self.server_menu.configure(values=servers or [""])
        if page is None:
            self._set_busy(False, t("queue.no_mta"))
            return
        self.server.set(page.server)
        self.page = page
        self.items = {i.id: i for i in page.items}
        self.tree.delete(*self.tree.get_children())
        for item in page.items:
            self.tree.insert(
                "",
                "end",
                iid=item.id,
                values=(
                    item.id,
                    _fmt_time(item.time),
                    item.size,
                    item.sender,
                    item.recipients,
                    item.reason,
                ),
            )
        self._show_summary(page)
        text = t(
            "queue.updated",
            time=datetime.now().strftime("%H:%M:%S"),
            scan=_fmt_time(page.scan_time) or "-",
        )
        if page.scanning:
            text = t("queue.scanning")
        self._set_busy(False, text)

    def _show_summary(self, page: api.QueuePage) -> None:
        lines = [t("queue.total", total=page.total), ""]
        for kind, entries in sorted(page.summaries.items()):
            lines.append(f"[{t('queue.summary.' + kind)}]")
            lines += [f"  {e.count:>5}  {e.text}" for e in entries[:10]]
            lines.append("")
        self.summary.configure(state="normal")
        self.summary.delete("1.0", "end")
        self.summary.insert("end", "\n".join(lines))
        self.summary.configure(state="disabled")

    # -- paging --------------------------------------------------------------
    def _update_paging(self) -> None:
        page = self.page
        if page is None or not page.items:
            self.page_label.configure(text="")
            self.prev_btn.configure(state="disabled")
            self.next_btn.configure(state="disabled")
            return
        first, last = page.offset + 1, page.offset + len(page.items)
        self.page_label.configure(text=t("queue.range", first=first, last=last, total=page.total))
        self.prev_btn.configure(
            state="normal" if page.offset > 0 and not self._busy else "disabled"
        )
        self.next_btn.configure(state="normal" if page.more and not self._busy else "disabled")

    def _prev(self) -> None:
        self.offset = max(0, self.offset - api.DEFAULT_LIMIT)
        self.load(keep_offset=True)

    def _next(self) -> None:
        if self.page is not None:
            self.offset = self.page.offset + len(self.page.items)
            self.load(keep_offset=True)

    # -- actions -------------------------------------------------------------
    def _action(self, op: str) -> None:
        ids = list(self.tree.selection())
        if not ids or self.page is None:
            self.state_label.configure(text=t("queue.select_first"))
            return
        try:
            change = actions.plan_action(self.page.server, self.page.queue, op, ids, self.items)
        except ValueError as exc:
            self.state_label.configure(text=str(exc))
            return
        self._confirm_and_run(change)

    def _flush(self) -> None:
        server = self.server.get()
        if not server:
            self.state_label.configure(text=t("queue.press_load"))
            return
        self._confirm_and_run(actions.plan_flush(server))

    def _confirm_and_run(self, change: PlannedChange) -> None:
        if self._busy or self.profile is None:
            return
        dry_run = bool(self.dry_run.get()) or not self.profile.write_mode_enabled
        if not ask_confirmation(self, change, dry_run=dry_run):
            return
        profile = self.profile
        self._set_busy(True, t("queue.working"))

        def work() -> str:
            client = None if dry_run else self._get_client()
            return actions.run_action(client, profile, change, dry_run=dry_run)

        def done(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            if error is not None:
                self._set_busy(False, t("queue.error", detail=str(redact(str(error)))))
                return
            self._set_busy(False, t(f"write.result.{result}"))
            if hasattr(self.app, "log_line"):
                self.app.log_line(f"[{profile.name}] {change.summary}: {result}")
            if not dry_run:
                self.load(scan=True, keep_offset=True)  # the cached scan is stale

        run_in_background(self, work, done)
