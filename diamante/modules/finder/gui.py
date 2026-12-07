"""Finder tab (CustomTkinter). Read-only.

One box, four questions: search everywhere, whose is this address, alias conflicts and the
tree of a nested list. Problems (conflicts, cycles) are written in words, not only coloured.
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
from diamante.modules.finder import api
from diamante.modules.queue.gui import _style_tree

MODES = ("text", "owner", "conflicts", "tree")
COLUMNS = (("name", 320), ("info", 260), ("detail", 320))


class FinderTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._busy = False
        self.result: tuple[str, Any] | None = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        form = ctk.CTkFrame(self, fg_color="transparent")
        form.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.mode_names = {t(f"find.mode.{m}"): m for m in MODES}
        self.mode = ctk.StringVar(value=next(iter(self.mode_names)))
        ctk.CTkOptionMenu(
            form, values=list(self.mode_names), variable=self.mode, command=self._on_mode
        ).pack(side="left")
        self.query = ctk.CTkEntry(form, width=300, placeholder_text=t("find.placeholder"))
        self.query.pack(side="left", padx=6)
        self.query.bind("<Return>", lambda _e: self.run())
        ctk.CTkLabel(form, text=t("find.domain")).pack(side="left", padx=(6, 4))
        self.domain = ctk.CTkEntry(form, width=180, placeholder_text="example.org")
        self.domain.pack(side="left")

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        self.run_btn = ctk.CTkButton(bar, text=t("find.run"), command=self.run)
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
        self.tree.heading("#0", text=t("find.col.group"))
        self.tree.column("#0", width=220, stretch=False)
        for col, width in COLUMNS:
            self.tree.heading(col, text=t(f"find.col.{col}"))
            self.tree.column(col, width=width, stretch=True)
        self.tree.tag_configure("problem", foreground=themes.DANGER)
        scroll_y = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll_y.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        self._on_mode(self.mode.get())

    @property
    def mode_id(self) -> str:
        return self.mode_names[self.mode.get()]

    def _on_mode(self, _value: str) -> None:
        mode = self.mode_id
        self.query.configure(state="disabled" if mode == "conflicts" else "normal")
        self.domain.configure(state="normal" if mode in ("text", "conflicts") else "disabled")

    def run(self) -> None:
        if self._busy or self.profile is None:
            return
        mode = self.mode_id
        query = self.query.get().strip() if mode != "conflicts" else ""
        domain = self.domain.get().strip() or None
        if mode != "conflicts" and not query:
            self.status.configure(text=t("find.need_query"))
            return
        profile = self.profile
        try:  # keyring on the Tk thread
            password = secrets.require_password(profile.id)
        except DiamanteError as exc:
            self.status.configure(text=str(exc))
            return
        self._busy = True
        self.run_btn.configure(state="disabled")
        self.status.configure(text=t("find.running"))

        def work() -> tuple[str, Any]:
            with SoapClient(profile, lambda: password) as client:
                client.login()
                if mode == "text":
                    return mode, api.search(client, query, domain=domain)
                if mode == "owner":
                    return mode, api.owner_of(client, query)
                if mode == "conflicts":
                    return mode, api.conflicts(client, domain=domain)
                return mode, api.dl_tree(client, query)

        run_in_background(self, work, self._done)

    def _done(self, result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        self._busy = False
        self.run_btn.configure(state="normal")
        if error is not None:
            self.status.configure(text=t("find.failed", detail=str(redact(str(error)))))
            return
        self.result = result
        self.render()

    # ------------------------------------------------------------------ rendering
    def _matches(self, *texts: str) -> bool:
        needle = self.filter.get().strip().lower()
        return not needle or needle in " ".join(texts).lower()

    def _entry_values(self, e: api.DirEntry) -> tuple[str, str, str]:
        if e.kind == "alias":
            return e.name, t("find.points_to", target=e.target or "?"), e.target_type
        info = " ".join(x for x in (e.display, f"<{e.status}>" if e.status else "") if x)
        extra = [a for a in e.addresses if a != e.name.lower()]
        if e.dynamic:
            extra.insert(0, t("find.dynamic"))
        return e.name, info, ", ".join(extra)

    def _group(self, title: str, rows: list[tuple[tuple[str, str, str], bool]]) -> int:
        rows = [(v, p) for v, p in rows if self._matches(*v)]
        if not rows:
            return 0
        parent = self.tree.insert("", "end", text=f"{title} ({len(rows)})", open=True)
        for values, problem in rows:
            self.tree.insert(
                parent, "end", text="", values=values, tags=("problem",) if problem else ()
            )
        return len(rows)

    def render(self) -> None:
        self.tree.delete(*self.tree.get_children())
        if self.result is None:
            return
        mode, data = self.result
        getattr(self, f"_render_{mode}")(data)

    def _render_text(self, found: list[api.DirEntry]) -> None:
        shown = 0
        for kind in api.KINDS:
            rows = [(self._entry_values(e), False) for e in found if e.kind == kind]
            shown += self._group(t(f"find.kind.{kind}"), rows)
        text = t("find.count", count=shown)
        if len(found) >= api.MAX_RESULTS:
            text += " — " + t("find.capped", limit=api.MAX_RESULTS)
        self.status.configure(text=text)

    def _render_owner(self, owners: api.Owners) -> None:
        dangling = {a.name for a in owners.dangling}
        self._group(
            t("find.owners"), [(self._entry_values(e), owners.conflict) for e in owners.owners]
        )
        self._group(
            t("find.kind.alias"),
            [(self._entry_values(a), a.name in dangling) for a in owners.aliases],
        )
        if owners.conflict:
            text = t("find.conflict")
        elif dangling:
            text = t("find.dangling", alias=", ".join(sorted(dangling)))
        elif not owners.owners:
            text = t("find.nobody", address=owners.address)
        else:
            text = t("find.owner_ok")
        self.status.configure(text=text)

    def _render_conflicts(self, found: list[api.Conflict]) -> None:
        for kind in ("shared", "dangling"):
            rows = [
                ((c.address, t(f"find.conflict.{kind}"), ", ".join(c.objects)), True)
                for c in found
                if c.kind == kind
            ]
            self._group(t(f"find.conflict.{kind}"), rows)
        self.status.configure(
            text=t("find.conflicts_count", count=len(found)) if found else t("find.no_conflicts")
        )

    def _render_tree(self, tree: api.ListTree) -> None:
        needle = self.filter.get().strip()
        if not needle:  # the hierarchy only makes sense unfiltered
            self._insert_node("", tree.root)
        rows = [((a, t("find.kind.recipient"), ""), False) for a in tree.recipients]
        self._group(t("find.recipients"), rows)
        cycles = [((c, t("find.node.cycle"), ""), True) for c in tree.cycles]
        self._group(t("find.cycles"), cycles)
        text = t("find.tree_summary", people=len(tree.recipients), lists=tree.lists)
        if tree.cycles:
            text += " — " + t("find.cycles_found", count=len(tree.cycles))
        if tree.truncated:
            text += " — " + t("find.truncated")
        self.status.configure(text=text)

    def _insert_node(self, parent: str, node: api.Node) -> None:
        problem = node.kind in ("cycle", "deep")
        info = t(f"find.node.{node.kind}")
        item = self.tree.insert(
            parent,
            "end",
            text="▸" if node.kind == "list" else "·",
            values=(
                node.name,
                info,
                t("find.members", count=len(node.children)) if node.children else "",
            ),
            open=parent == "",
            tags=("problem",) if problem else (),
        )
        for child in node.children:
            self._insert_node(item, child)
