"""Who-has-access tab (CustomTkinter). Read-only.

Results are a table grouped by kind of access; a denied right is marked in words
("DENY"), not only by colour.
"""

from __future__ import annotations

from tkinter import ttk
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.gui import themes
from diamante.gui.util import run_in_background
from diamante.modules.queue.gui import _style_tree
from diamante.modules.whohas.api import TARGETS, AccessEntry, lookup

KIND_ORDER = ("grant", "domain-grant", "owner", "share", "member")
COLUMNS = (("who", 260), ("type", 70), ("permission", 200), ("on", 220), ("via", 260))


class WhoHasTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._busy = False
        self.entries: list[AccessEntry] = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        form = ctk.CTkFrame(self, fg_color="transparent")
        form.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.target_names = {t(f"who.target.{k}"): k for k in TARGETS}
        self.target = ctk.StringVar(value=next(iter(self.target_names)))
        ctk.CTkOptionMenu(
            form, values=list(self.target_names), variable=self.target, command=self._on_target
        ).pack(side="left")
        self.name = ctk.CTkEntry(form, width=280, placeholder_text="name@example.org")
        self.name.pack(side="left", padx=6)
        self.name.bind("<Return>", lambda _e: self.run())
        self.folder = ctk.CTkEntry(form, width=160, placeholder_text="/Calendar")
        self.folder.pack(side="left")
        self.expand = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(form, text=t("who.expand"), variable=self.expand).pack(
            side="left", padx=(12, 0)
        )
        self.members = ctk.BooleanVar(value=True)
        self.members_box = ctk.CTkCheckBox(form, text=t("who.members"), variable=self.members)
        self.members_box.pack(side="left", padx=(12, 0))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        self.run_btn = ctk.CTkButton(bar, text=t("who.run"), command=self.run)
        self.run_btn.pack(side="left")
        ctk.CTkLabel(bar, text=t("cmp.filter")).pack(side="left", padx=(12, 4))
        self.filter = ctk.CTkEntry(bar, width=180)
        self.filter.pack(side="left")
        self.filter.bind("<KeyRelease>", lambda _e: self.render())
        self.status = ctk.CTkLabel(bar, text="")
        self.status.pack(side="left", padx=10)

        holder = ctk.CTkFrame(self)
        holder.grid(row=2, column=0, sticky="nsew")
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        _style_tree(self)
        self.tree = ttk.Treeview(
            holder, columns=[c for c, _ in COLUMNS], show="tree headings", selectmode="extended"
        )
        self.tree.heading("#0", text=t("who.col.kind"))
        self.tree.column("#0", width=180, stretch=False)
        for col, width in COLUMNS:
            self.tree.heading(col, text=t(f"who.col.{col}"))
            self.tree.column(col, width=width, stretch=col in ("who", "via"))
        self.tree.tag_configure("deny", foreground=themes.DANGER)
        scroll_y = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll_y.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        self._on_target(self.target.get())

    @property
    def target_id(self) -> str:
        return self.target_names[self.target.get()]

    def _on_target(self, _value: str) -> None:
        self.folder.configure(state="normal" if self.target_id == "folder" else "disabled")
        self.members_box.configure(state="normal" if self.target_id == "dl" else "disabled")

    def run(self) -> None:
        if self._busy or self.profile is None:
            return
        name = self.name.get().strip()
        folder = self.folder.get().strip() if self.target_id == "folder" else None
        if not name or (self.target_id == "folder" and not folder):
            self.status.configure(text=t("who.need_name"))
            return
        profile = self.profile
        try:  # keyring on the Tk thread
            password = secrets.require_password(profile.id)
        except DiamanteError as exc:
            self.status.configure(text=str(exc))
            return
        target, expand, members = self.target_id, bool(self.expand.get()), bool(self.members.get())
        self._busy = True
        self.run_btn.configure(state="disabled")
        self.status.configure(text=t("who.running"))

        def work() -> list[AccessEntry]:
            with SoapClient(profile, lambda: password) as client:
                client.login()
                return lookup(
                    client,
                    target,
                    name,
                    folder=folder,
                    expand=expand,
                    include_members=members,
                )

        run_in_background(self, work, self._done)

    def _done(self, result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        self._busy = False
        self.run_btn.configure(state="normal")
        if error is not None:
            self.status.configure(text=t("who.failed", detail=str(redact(str(error)))))
            return
        self.entries = result
        self.render()

    def render(self) -> None:
        self.tree.delete(*self.tree.get_children())
        needle = self.filter.get().strip().lower()
        shown = 0
        for kind in KIND_ORDER:
            group = [e for e in self.entries if e.kind == kind]
            if needle:
                group = [
                    e
                    for e in group
                    if needle in " ".join((e.who, e.permission, e.what, e.via)).lower()
                ]
            if not group:
                continue
            parent = self.tree.insert(
                "", "end", text=f"{t(f'who.kind.{kind}')} ({len(group)})", open=True
            )
            for e in sorted(group, key=lambda x: (x.via != "", x.who.lower(), x.what)):
                permission = ("DENY " if e.deny else "") + e.permission
                self.tree.insert(
                    parent,
                    "end",
                    text="",
                    values=(e.who, e.who_type, permission, e.what, e.via),
                    tags=("deny",) if e.deny else (),
                )
                shown += 1
        self.status.configure(text=t("who.count", count=shown) if self.entries else t("who.none"))
