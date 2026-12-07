"""Bulk tab (CustomTkinter): Align, Clone and CSV, each in its own sub-tab.

Reading and planning run in a worker thread (read-only calls). The plans are shown in
full; "Apply" asks for confirmation (every step of every plan) and runs them, or records
a dry run. Passwords are read from the keyring on the Tk thread.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.writes import PlannedChange
from diamante.gui import themes
from diamante.gui.confirm import ask_confirmation
from diamante.gui.util import run_in_background
from diamante.modules.accounts import plans
from diamante.modules.bulk import align, clone, csvbulk
from diamante.modules.bulk.align import ALL, Pick, Sessions, Snapshot, Target
from diamante.modules.compare.diff import digest_key, display_values
from diamante.modules.compare.export import section_title, status_text
from diamante.modules.queue.gui import _style_tree

SYMBOL = {"same": "=", "different": "≠", "missing": "±"}
SEP = "\x1f"  # separates section, key and value in tree item IDs

Pending = list[tuple[Profile, plans.Plan]]


def _text(box: ctk.CTkTextbox, lines: list[str]) -> None:
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("end", "\n".join(lines))
    box.configure(state="disabled")


def plan_lines(pending: Pending, errors: list[str]) -> list[str]:
    lines: list[str] = []
    for _profile, plan in pending:
        lines += plan.as_change().describe(max_lines=1000)
        if not plan.steps:
            lines.append("  " + t("account.nothing_to_do"))
        lines.append("")
    return lines + errors


def combined_change(pending: Pending) -> PlannedChange:
    lines: list[str] = []
    for _profile, plan in pending:
        lines += plan.as_change().describe(max_lines=1000)
    targets = ", ".join(plan.account for _p, plan in pending)
    return PlannedChange(
        "bulk.plans", targets, t("bulk.confirm_summary", count=len(pending)), tuple(lines)
    )


class _PlanPanel(ctk.CTkFrame):
    """The plans to apply, the dry-run switch and the Apply button of one sub-tab."""

    def __init__(self, master: Any, owner: BulkTab) -> None:
        super().__init__(master, fg_color="transparent")
        self.owner = owner
        self.pending: Pending = []
        self.after_apply: Callable[[], None] | None = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew")
        self.dry_run = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(bar, text=t("write.dry_run"), variable=self.dry_run).pack(side="left")
        self.apply_btn = ctk.CTkButton(
            bar, text=t("bulk.apply"), command=self.apply, state="disabled"
        )
        self.apply_btn.pack(side="left", padx=8)
        self.status = ctk.CTkLabel(bar, text="", justify="left")
        self.status.pack(side="left", padx=6)
        self.box = ctk.CTkTextbox(self, wrap="none", height=160)
        self.box.grid(row=1, column=0, sticky="nsew", pady=(4, 0))
        self.box.configure(state="disabled")

    def show(self, pending: Pending, errors: list[str]) -> None:
        self.pending = [(p, plan) for p, plan in pending if plan.steps]
        _text(self.box, plan_lines(pending, errors))
        self.apply_btn.configure(state="normal" if self.pending else "disabled")
        self.status.configure(
            text=t("bulk.planned", count=len(self.pending))
            if self.pending
            else t("account.nothing_to_do")
        )

    def apply(self) -> None:
        if not self.pending or self.owner.busy:
            return
        dry_run = bool(self.dry_run.get())
        if not dry_run:
            for profile in {p.id: p for p, _plan in self.pending}.values():
                if not profile.write_mode_enabled:
                    self.status.configure(text=t("write.disabled", name=profile.name))
                    return
        if not ask_confirmation(self, combined_change(self.pending), dry_run=dry_run):
            return
        try:
            password = self.owner.passwords([p for p, _plan in self.pending])
        except DiamanteError as exc:
            self.status.configure(text=str(exc))
            return
        pending = list(self.pending)
        self.owner.set_busy(True)
        self.status.configure(text=t("queue.working"))

        def work() -> list[str]:
            lines: list[str] = []
            with Sessions(password) as sessions:
                for profile, plan in pending:
                    lines.append(plan.title)
                    try:
                        client = None if dry_run else sessions.get(profile)
                        results = plans.run_plan(client, profile, plan, dry_run=dry_run)
                    except DiamanteError as exc:
                        lines.append(f"  error: {redact(str(exc))}")
                        continue
                    for i, r in enumerate(results, start=1):
                        lines.append(f"  {i}. [{r.result}] {r.summary}")
                        if r.result not in ("ok", "dry-run") and r.rollback:
                            lines.append(f"       undo: {r.rollback}")
            return lines

        def done(lines: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            self.owner.set_busy(False)
            if error is not None:
                self.status.configure(text=t("cmp.failed", detail=str(redact(str(error)))))
                return
            _text(self.box, lines)
            failed = any(
                "[error" in line or "[not-run]" in line or "error:" in line for line in lines
            )
            self.status.configure(text=t("bulk.some_failed") if failed else t("account.done"))
            self.pending = []
            self.apply_btn.configure(state="disabled")
            if hasattr(self.owner.app, "log_line"):
                self.owner.app.log_line(
                    f"bulk: {len(pending)} plan(s) {'failed' if failed else 'ok'}"
                    f"{' (dry run)' if dry_run else ''}"
                )
            if self.after_apply is not None and not dry_run and not failed:
                self.after_apply()

        run_in_background(self, work, done)


class BulkTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile: Profile | None = app.current
        self.profiles: list[Profile] = list(app.store.all()) if hasattr(app, "store") else []
        if self.profile and all(p.id != self.profile.id for p in self.profiles):
            self.profiles.insert(0, self.profile)
        self.busy = False
        self.source: Snapshot | None = None
        self.receivers: list[Snapshot] = []
        digest_key()  # keyring read on the Tk thread
        self._buttons: list[ctk.CTkButton] = []
        tabs = ctk.CTkTabview(self)
        tabs.pack(fill="both", expand=True)
        self._build_align(tabs.add(t("bulk.tab.align")))
        self._build_clone(tabs.add(t("bulk.tab.clone")))
        self._build_csv(tabs.add(t("bulk.tab.csv")))

    # -- helpers -------------------------------------------------------------------
    def _profile_menu(self, parent: Any) -> ctk.StringVar:
        names = [p.name for p in self.profiles] or [""]
        var = ctk.StringVar(value=self.profile.name if self.profile else names[0])
        ctk.CTkOptionMenu(parent, values=names, variable=var, width=150).pack(side="left", padx=4)
        return var

    def _by_name(self, name: str) -> Profile:
        for p in self.profiles:
            if p.name == name:
                return p
        raise ValueError(t("bulk.no_profile"))

    def _button(self, parent: Any, key: str, command: Callable[[], None]) -> ctk.CTkButton:
        button = ctk.CTkButton(parent, text=t(key), command=command)
        button.pack(side="left", padx=4)
        self._buttons.append(button)
        return button

    def passwords(self, profiles: list[Profile]) -> Callable[[Profile], str]:
        """Read every password now (Tk thread); the result is used by worker threads."""
        found = {p.id: secrets.require_password(p.id) for p in profiles}
        return lambda p: found[p.id]

    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        for button in self._buttons:
            button.configure(state="disabled" if busy else "normal")

    def _start(
        self,
        status: ctk.CTkLabel,
        profiles: list[Profile],
        work: Callable[[Callable[[Profile], str]], Any],
        done: Callable[[Any], None],
    ) -> None:
        if self.busy:
            return
        try:
            password = self.passwords(profiles)
        except DiamanteError as exc:
            status.configure(text=str(exc))
            return
        self.set_busy(True)
        status.configure(text=t("cmp.running"))

        def finished(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            self.set_busy(False)
            if error is not None:
                status.configure(text=t("cmp.failed", detail=str(redact(str(error)))))
                return
            status.configure(text="")
            done(result)

        run_in_background(self, lambda: work(password), finished)

    # -- align -----------------------------------------------------------------------
    def _build_align(self, tab: Any) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(3, weight=1)
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(top, text=t("cmp.kind")).pack(side="left")
        self.kind_names = {t(f"bulk.kind.{k}"): k for k in align.KINDS}
        self.kind = ctk.StringVar(value=next(iter(self.kind_names)))
        ctk.CTkOptionMenu(top, values=list(self.kind_names), variable=self.kind).pack(
            side="left", padx=4
        )
        ctk.CTkLabel(top, text=t("bulk.source")).pack(side="left", padx=(12, 0))
        self.src_profile = self._profile_menu(top)
        self.src_name = ctk.CTkEntry(top, width=240, placeholder_text="name@example.org")
        self.src_name.pack(side="left", padx=4)

        rec = ctk.CTkFrame(tab, fg_color="transparent")
        rec.grid(row=1, column=0, sticky="ew", pady=4)
        ctk.CTkLabel(rec, text=t("bulk.receivers")).pack(side="left")
        self.dst_profile = self._profile_menu(rec)
        self.dst_names = ctk.CTkTextbox(rec, width=320, height=60)
        self.dst_names.pack(side="left", padx=4)
        ctk.CTkLabel(rec, text=t("bulk.receivers_hint"), justify="left").pack(side="left", padx=4)

        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew")
        self._button(bar, "bulk.read", self.read_align)
        self._button(bar, "bulk.plan", self.plan_align)
        self.align_status = ctk.CTkLabel(bar, text=t("bulk.pick_hint"), justify="left")
        self.align_status.pack(side="left", padx=8)

        panes = ctk.CTkFrame(tab, fg_color="transparent")
        panes.grid(row=3, column=0, sticky="nsew")
        panes.grid_columnconfigure(0, weight=1)
        panes.grid_rowconfigure(0, weight=3)
        panes.grid_rowconfigure(1, weight=2)
        holder = ctk.CTkFrame(panes)
        holder.grid(row=0, column=0, sticky="nsew")
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        _style_tree(self)
        self.tree = ttk.Treeview(holder, show="tree headings", selectmode="extended")
        self.tree.tag_configure("different", foreground=themes.DANGER)
        self.tree.tag_configure("missing", foreground=themes.WARNING)
        self.tree.tag_configure("section", font=("TkDefaultFont", 10, "bold"))
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.align_panel = _PlanPanel(panes, self)
        self.align_panel.grid(row=1, column=0, sticky="nsew", pady=(4, 0))
        self.align_panel.after_apply = self.read_align

    def _align_targets(self) -> tuple[str, Target, list[Target]]:
        kind = self.kind_names[self.kind.get()]
        source = self.src_name.get().strip()
        names = [n.strip() for n in self.dst_names.get("1.0", "end").splitlines() if n.strip()]
        if not source or not names:
            raise ValueError(t("bulk.need_source"))
        dst = self._by_name(self.dst_profile.get())
        return (
            kind,
            Target(self._by_name(self.src_profile.get()), source),
            [Target(dst, n) for n in dict.fromkeys(names)],
        )

    def read_align(self) -> None:
        try:
            kind, source, receivers = self._align_targets()
        except ValueError as exc:
            self.align_status.configure(text=str(exc))
            return

        def work(password: Callable[[Profile], str]) -> tuple[Snapshot, list[Snapshot]]:
            with Sessions(password) as sessions:
                return align.read_all(sessions, kind, source, receivers)

        def done(result: tuple[Snapshot, list[Snapshot]]) -> None:
            self.source, self.receivers = result
            self.render_align()
            self.align_status.configure(text=t("bulk.pick_hint"))

        profiles = [source.profile, *(r.profile for r in receivers)]
        self._start(self.align_status, profiles, work, done)

    def render_align(self) -> None:
        self.tree.delete(*self.tree.get_children())
        if self.source is None:
            return
        comparison = align.comparison(self.source, self.receivers)
        labels = comparison.labels()
        columns = [f"e{i}" for i in range(len(labels))] + ["status"]
        self.tree.configure(columns=columns)
        self.tree.heading("#0", text=t("cmp.col.key"))
        self.tree.column("#0", width=300, stretch=False)
        for col, label in zip(columns, labels, strict=False):
            self.tree.heading(col, text=label)
            self.tree.column(col, width=220, stretch=True)
        self.tree.heading("status", text=t("cmp.col.status"))
        self.tree.column("status", width=140, stretch=False)
        for section in comparison.sections:
            if section.id not in align.SECTIONS[self.source.kind] or not any(
                row.differs for row in section.rows
            ):
                continue
            parent = self.tree.insert(
                "",
                "end",
                iid=SEP.join((section.id, ALL, "")),
                text=t(section_title(section.id)) + " — " + t("bulk.whole_section"),
                open=True,
                tags=("section",),
            )
            for row in section.rows:
                if not row.differs:
                    continue
                cells = [c.replace("\n", ", ") or "—" for c in display_values(row)]
                cells.append(f"{SYMBOL[row.status]} {status_text(row.status)}")
                item = self.tree.insert(
                    parent,
                    "end",
                    iid=SEP.join((section.id, row.key, "")),
                    text=row.key,
                    values=cells,
                    tags=(row.status,),
                )
                values = sorted({v for vs in row.values if vs for v in vs})
                if section.id == "attrs" and len(values) > 1 and not row.secret:
                    for value in values:
                        self.tree.insert(
                            item,
                            "end",
                            iid=SEP.join((section.id, row.key, "=" + value)),
                            text=f"= {value}",
                            values=["✓" if vs and value in vs else "" for vs in row.values],
                        )

    def selected_picks(self) -> list[Pick]:
        picks = []
        for iid in self.tree.selection():
            section, key, value = iid.split(SEP)
            picks.append(Pick(section, key, value[1:] if value else None))
        return picks

    def plan_align(self) -> None:
        source, receivers = self.source, list(self.receivers)
        if source is None:
            self.align_status.configure(text=t("bulk.read_first"))
            return
        picks = self.selected_picks()
        if not picks:
            self.align_status.configure(text=t("bulk.pick_hint"))
            return

        def work(password: Callable[[Profile], str]) -> list[align.ReceiverPlan]:
            with Sessions(password) as sessions:
                return align.plan_all(sessions, source, receivers, picks)

        def done(result: list[align.ReceiverPlan]) -> None:
            pending = [(r.target.profile, r.plan) for r in result if r.plan is not None]
            errors = [f"{r.target.name}: {r.error}" for r in result if r.plan is None]
            self.align_panel.show(pending, errors)

        profiles = [r.profile for r in receivers]
        try:
            self._start(self.align_status, profiles, work, done)
        except ValueError as exc:
            self.align_status.configure(text=str(exc))

    # -- clone -----------------------------------------------------------------------
    def _build_clone(self, tab: Any) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(4, weight=1)
        row1 = ctk.CTkFrame(tab, fg_color="transparent")
        row1.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(row1, text=t("bulk.clone_source")).pack(side="left")
        self.clone_src_profile = self._profile_menu(row1)
        self.clone_src = ctk.CTkEntry(row1, width=260, placeholder_text="model@example.org")
        self.clone_src.pack(side="left", padx=4)
        row2 = ctk.CTkFrame(tab, fg_color="transparent")
        row2.grid(row=1, column=0, sticky="ew", pady=4)
        ctk.CTkLabel(row2, text=t("bulk.clone_new")).pack(side="left")
        self.clone_dst_profile = self._profile_menu(row2)
        self.clone_new = ctk.CTkEntry(row2, width=260, placeholder_text="new@example.org")
        self.clone_new.pack(side="left", padx=4)
        row3 = ctk.CTkFrame(tab, fg_color="transparent")
        row3.grid(row=2, column=0, sticky="ew")
        self.clone_own: dict[str, ctk.CTkEntry] = {}
        for attr in ("displayName", "givenName", "sn"):
            ctk.CTkLabel(row3, text=t(f"bulk.own.{attr}")).pack(side="left", padx=(0, 4))
            entry = ctk.CTkEntry(row3, width=150)
            entry.pack(side="left", padx=(0, 10))
            self.clone_own[attr] = entry
        row4 = ctk.CTkFrame(tab, fg_color="transparent")
        row4.grid(row=3, column=0, sticky="ew", pady=4)
        self.clone_lists = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(row4, text=t("bulk.clone_lists"), variable=self.clone_lists).pack(
            side="left"
        )
        self.clone_password = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(row4, text=t("bulk.clone_password"), variable=self.clone_password).pack(
            side="left", padx=12
        )
        self._button(row4, "bulk.plan", self.plan_clone)
        self.clone_status = ctk.CTkLabel(row4, text="", justify="left")
        self.clone_status.pack(side="left", padx=8)
        self.clone_panel = _PlanPanel(tab, self)
        self.clone_panel.grid(row=4, column=0, sticky="nsew")
        self._clone_password: str | None = None
        self.clone_panel.after_apply = self._show_clone_password

    def plan_clone(self) -> None:
        try:
            src_profile = self._by_name(self.clone_src_profile.get())
            dst_profile = self._by_name(self.clone_dst_profile.get())
        except ValueError as exc:
            self.clone_status.configure(text=str(exc))
            return
        source, new_name = self.clone_src.get().strip(), self.clone_new.get().strip()
        if not source or not new_name:
            self.clone_status.configure(text=t("bulk.need_source"))
            return
        own = {k: e.get().strip() for k, e in self.clone_own.items() if e.get().strip()}
        lists = bool(self.clone_lists.get())
        self._clone_password = plans.generate_password() if self.clone_password.get() else None
        password = self._clone_password

        def work(pw: Callable[[Profile], str]) -> plans.Plan:
            with Sessions(pw) as sessions:
                snap = align.read_snapshot(
                    sessions.get(src_profile), src_profile, "account", source
                )
                return clone.plan_clone(
                    sessions.get(dst_profile),
                    snap,
                    new_name,
                    dst_profile,
                    password=password,
                    lists=lists,
                    own=own,
                )

        def done(plan: plans.Plan) -> None:
            self.clone_panel.show([(dst_profile, plan)], [])

        self._start(self.clone_status, [src_profile, dst_profile], work, done)

    def _show_clone_password(self) -> None:
        if self._clone_password:
            from diamante.modules.accounts.gui import PasswordDialog

            PasswordDialog(self, self._clone_password)
            self._clone_password = None

    # -- CSV -------------------------------------------------------------------------
    def _build_csv(self, tab: Any) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(bar, text=t("bulk.csv_profile")).pack(side="left")
        self.csv_profile = self._profile_menu(bar)
        self._button(bar, "bulk.csv_open", self.open_csv)
        self._button(bar, "bulk.csv_template", self.save_template)
        self.csv_status = ctk.CTkLabel(bar, text=t("bulk.csv_hint"), justify="left")
        self.csv_status.pack(side="left", padx=8)
        self.csv_panel = _PlanPanel(tab, self)
        self.csv_panel.grid(row=1, column=0, sticky="nsew", pady=(4, 0))

    def open_csv(self) -> None:
        chosen = filedialog.askopenfilename(parent=self, filetypes=[("CSV", "*.csv"), ("*", "*.*")])
        if chosen:
            self.preview_csv(Path(chosen))

    def preview_csv(self, path: Path) -> None:
        try:
            profile = self._by_name(self.csv_profile.get())
            rows = csvbulk.parse_csv(path.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError, UnicodeDecodeError) as exc:
            self.csv_status.configure(text=str(exc))
            return

        def work(password: Callable[[Profile], str]) -> list[csvbulk.RowPlan]:
            with Sessions(password) as sessions:
                return csvbulk.preview(sessions.get(profile), rows)

        def done(result: list[csvbulk.RowPlan]) -> None:
            pending = [(profile, r.plan) for r in result if r.plan is not None]
            errors = [
                t("bulk.row_error", line=r.row.line, error=r.error)
                for r in result
                if r.plan is None
            ]
            self.csv_panel.show(pending, errors)
            self.csv_status.configure(
                text=t("bulk.csv_summary", rows=len(result), changes=len(self.csv_panel.pending))
            )

        self._start(self.csv_status, [profile], work, done)

    def save_template(self) -> None:
        chosen = filedialog.asksaveasfilename(
            parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")]
        )
        if not chosen:
            return
        try:
            Path(chosen).write_text(csvbulk.template(), encoding="utf-8")
        except OSError as exc:
            self.csv_status.configure(text=str(exc))
            return
        self.csv_status.configure(text=t("report.saved", path=chosen))
