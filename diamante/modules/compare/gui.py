"""Compare tab (CustomTkinter). Read-only: it only reads the directory.

Up to four objects, each read from any saved profile; the result is a table with one
column per object, grouped by section. Every row carries a status in words and a
symbol, so differences never depend on colour alone.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.gui import themes
from diamante.gui.confirm import ask_confirmation
from diamante.gui.util import run_in_background
from diamante.modules.audit_reports import default_output_folder
from diamante.modules.audit_reports.writers import write
from diamante.modules.compare import snapshots
from diamante.modules.compare.diff import Comparison, digest_key, display_values
from diamante.modules.compare.export import section_title, status_text, to_report
from diamante.modules.compare.sources import (
    DELEGATED_KINDS,
    KINDS,
    Options,
    Target,
    compare_with_snapshot,
    events_access_change,
    run_comparison,
)
from diamante.modules.queue.gui import _style_tree

SLOTS = 4
SYMBOL = {"same": "=", "different": "≠", "missing": "±"}


class CompareTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile: Profile | None = app.current
        self.profiles: list[Profile] = list(app.store.all()) if hasattr(app, "store") else []
        if self.profile and all(p.id != self.profile.id for p in self.profiles):
            self.profiles.insert(0, self.profile)
        self.comparison: Comparison | None = None
        digest_key()  # keyring read on the Tk thread, before any worker needs it
        self._busy = False
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # -- what to compare ---------------------------------------------------
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ctk.CTkLabel(top, text=t("cmp.kind")).pack(side="left")
        self.kind_names = {t(f"cmp.kind.{k}"): k for k in KINDS}
        self.kind = ctk.StringVar(value=next(iter(self.kind_names)))
        ctk.CTkOptionMenu(
            top, values=list(self.kind_names), variable=self.kind, command=self._on_kind
        ).pack(side="left", padx=6)
        self.effective = ctk.BooleanVar(value=True)
        self.effective_box = ctk.CTkCheckBox(top, text=t("cmp.effective"), variable=self.effective)
        self.effective_box.pack(side="left", padx=(12, 0))
        self.show_hidden = ctk.BooleanVar(value=False)
        self.hidden_box = ctk.CTkCheckBox(top, text=t("cmp.show_hidden"), variable=self.show_hidden)
        self.hidden_box.pack(side="left", padx=(12, 0))
        # events only: the range and, optionally, one calendar
        self.range_frame = ctk.CTkFrame(top, fg_color="transparent")
        self.range_frame.pack(side="left", padx=(12, 0))
        ctk.CTkLabel(self.range_frame, text=t("cal.from")).pack(side="left")
        self.range_from = ctk.CTkEntry(self.range_frame, width=100, placeholder_text="YYYY-MM-DD")
        self.range_from.insert(0, date.today().isoformat())
        self.range_from.pack(side="left", padx=4)
        ctk.CTkLabel(self.range_frame, text=t("cal.to")).pack(side="left")
        self.range_to = ctk.CTkEntry(self.range_frame, width=100, placeholder_text="YYYY-MM-DD")
        self.range_to.insert(0, (date.today() + timedelta(days=31)).isoformat())
        self.range_to.pack(side="left", padx=4)
        self.range_folder = ctk.CTkEntry(
            self.range_frame, width=120, placeholder_text=t("cal.all_calendars")
        )
        self.range_folder.pack(side="left", padx=4)

        slots = ctk.CTkFrame(self, fg_color="transparent")
        slots.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        names = [p.name for p in self.profiles] or [""]
        default = self.profile.name if self.profile else names[0]
        self.slot_profiles: list[ctk.StringVar] = []
        self.slot_names: list[ctk.CTkEntry] = []
        for i in range(SLOTS):
            ctk.CTkLabel(slots, text=t("cmp.object", n=i + 1)).grid(
                row=i // 2, column=(i % 2) * 3, sticky="w", padx=(0 if i % 2 == 0 else 16, 4)
            )
            var = ctk.StringVar(value=default)
            ctk.CTkOptionMenu(slots, values=names, variable=var, width=150).grid(
                row=i // 2, column=(i % 2) * 3 + 1, sticky="w", pady=2
            )
            entry = ctk.CTkEntry(slots, width=260, placeholder_text="name@example.org")
            entry.grid(row=i // 2, column=(i % 2) * 3 + 2, sticky="w", padx=4, pady=2)
            self.slot_profiles.append(var)
            self.slot_names.append(entry)

        # -- actions -------------------------------------------------------------
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", pady=(0, 4))
        self.compare_btn = ctk.CTkButton(bar, text=t("cmp.run"), command=self.run)
        self.compare_btn.pack(side="left")
        self.export_btn = ctk.CTkButton(
            bar, text=t("cmp.export"), command=self.export, state="disabled"
        )
        self.export_btn.pack(side="left", padx=6)
        self.save_btn = ctk.CTkButton(
            bar, text=t("snap.save"), command=self.save_snapshots, state="disabled"
        )
        self.save_btn.pack(side="left")
        self.since_btn = ctk.CTkButton(bar, text=t("snap.compare"), command=self.since_snapshot)
        self.since_btn.pack(side="left", padx=6)
        self.only_diff = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            bar, text=t("cmp.only_differences"), variable=self.only_diff, command=self.render
        ).pack(side="left", padx=(12, 0))
        ctk.CTkLabel(bar, text=t("cmp.filter")).pack(side="left", padx=(12, 4))
        self.filter = ctk.CTkEntry(bar, width=180, placeholder_text="zimbraFeature")
        self.filter.pack(side="left")
        self.filter.bind("<KeyRelease>", lambda _e: self.render())
        self.status = ctk.CTkLabel(bar, text="", justify="left")
        self.status.pack(side="left", padx=10)

        # -- result --------------------------------------------------------------
        holder = ctk.CTkFrame(self)
        holder.grid(row=3, column=0, sticky="nsew")
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        _style_tree(self)
        self.tree = ttk.Treeview(holder, show="tree headings", selectmode="extended")
        self.tree.tag_configure("different", foreground=themes.DANGER)
        self.tree.tag_configure("missing", foreground=themes.WARNING)
        self.tree.tag_configure("section", font=("TkDefaultFont", 10, "bold"))
        scroll_y = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        scroll_x = ttk.Scrollbar(holder, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        self.tree.bind("<Control-c>", self._copy)
        self._on_kind(self.kind.get())

    # -- inputs ----------------------------------------------------------------
    @property
    def kind_id(self) -> str:
        return self.kind_names[self.kind.get()]

    def _on_kind(self, _value: str) -> None:
        self.effective_box.configure(state="normal" if self.kind_id == "account" else "disabled")
        directory = self.kind_id in ("account", "cos", "dl")
        self.hidden_box.configure(state="normal" if directory else "disabled")
        state = "normal" if self.kind_id in DELEGATED_KINDS else "disabled"
        for widget in (self.range_from, self.range_to, self.range_folder):
            widget.configure(state=state)
        placeholder = "cos-name" if self.kind_id == "cos" else "name@example.org"
        for entry in self.slot_names:
            entry.configure(placeholder_text=placeholder)

    def targets(self) -> list[Target]:
        by_name = {p.name: p for p in self.profiles}
        out = []
        for var, entry in zip(self.slot_profiles, self.slot_names, strict=True):
            name = entry.get().strip()
            profile = by_name.get(var.get())
            if name and profile is not None:
                out.append(Target(profile, name))
        return out

    # -- run ---------------------------------------------------------------------
    def run(self) -> None:
        if self._busy:
            return
        targets = self.targets()
        if len(targets) < 2:
            self.status.configure(text=t("cmp.need_two"))
            return
        # Read the passwords on the Tk thread (keyring backends may not be thread-safe).
        passwords: dict[str, str] = {}
        try:
            for target in targets:
                if target.profile.id not in passwords:
                    passwords[target.profile.id] = secrets.require_password(target.profile.id)
        except DiamanteError as exc:
            self.status.configure(text=str(exc))
            return
        kind = self.kind_id
        try:
            options = self.build_options()
        except ValueError:
            self.status.configure(text=t("cal.bad_range"))
            return
        if kind in DELEGATED_KINDS and not self._confirm_delegation(targets, options):
            return
        self._busy = True
        self.compare_btn.configure(state="disabled")
        self.status.configure(text=t("cmp.running"))

        def work() -> Comparison:
            return run_comparison(kind, targets, lambda p: passwords[p.id], options)

        run_in_background(self, work, self._done)

    def build_options(self) -> Options:
        options = Options(
            effective=bool(self.effective.get()), show_hidden=bool(self.show_hidden.get())
        )
        if self.kind_id not in DELEGATED_KINDS:
            return options
        start = datetime.fromisoformat(self.range_from.get().strip()).astimezone()
        end = datetime.fromisoformat(self.range_to.get().strip()).astimezone()
        folder = self.range_folder.get().strip() or None
        options = Options(start=start, end=end, folder=folder)
        options.event_range()  # validates the order
        return options

    def _confirm_delegation(self, targets: list[Target], options: Options) -> bool:
        """Other people's calendars: write mode, then a confirmation (audited on open)."""
        change = events_access_change(targets, options)
        if not change.lines:
            return True
        for target in targets:
            if target.profile.use_admin and not target.profile.write_mode_enabled:
                self.status.configure(text=t("mbx.write_mode_needed", name=target.profile.name))
                return False
        return ask_confirmation(self, change, dry_run=False)

    def _done(self, result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        self._busy = False
        self.compare_btn.configure(state="normal")
        if error is not None:
            self.status.configure(text=t("cmp.failed", detail=str(redact(str(error)))))
            return
        self.comparison = result
        self.export_btn.configure(state="normal")
        can_save = result.kind in snapshots.KINDS and not result.entities[0].source.startswith(
            t("snap.label")
        )
        self.save_btn.configure(state="normal" if can_save else "disabled")
        self.render()

    # -- snapshots -----------------------------------------------------------------
    def save_snapshots(self) -> None:
        """Save every object of the current comparison as read (no secret is stored)."""
        comparison = self.comparison
        if comparison is None or comparison.kind not in snapshots.KINDS:
            return
        by_name = {p.name: p for p in self.profiles}
        saved = []
        try:
            for entity in comparison.entities:
                profile = by_name.get(entity.source)
                if profile is not None:
                    saved.append(snapshots.save(entity, profile))
        except (OSError, snapshots.SnapshotError) as exc:
            self.status.configure(text=t("cmp.failed", detail=str(exc)))
            return
        self.status.configure(text=t("snap.saved_count", count=len(saved)))

    def since_snapshot(self) -> None:
        """Object 1 now, next to its latest snapshot ("what changed since")."""
        if self._busy:
            return
        kind = self.kind_id
        targets = self.targets()
        if kind not in snapshots.KINDS or not targets:
            self.status.configure(text=t("snap.need_object"))
            return
        target = targets[0]
        try:
            path = snapshots.find(target.profile, kind, target.name)
            password = secrets.require_password(target.profile.id)
        except (snapshots.SnapshotError, DiamanteError) as exc:
            self.status.configure(text=str(exc))
            return
        options = Options(show_hidden=bool(self.show_hidden.get()))
        label = t("snap.label")
        self._busy = True
        self.compare_btn.configure(state="disabled")
        self.status.configure(text=t("cmp.running"))

        def work() -> Comparison:
            return compare_with_snapshot(
                kind, target, path, lambda p: password, options, label=label
            )

        run_in_background(self, work, self._done)

    # -- table ---------------------------------------------------------------------
    def render(self) -> None:
        comparison = self.comparison
        self.tree.delete(*self.tree.get_children())
        if comparison is None:
            return
        labels = comparison.labels()
        columns = [f"e{i}" for i in range(len(labels))] + ["status"]
        self.tree.configure(columns=columns)
        self.tree.heading("#0", text=t("cmp.col.key"))
        self.tree.column("#0", width=280, stretch=False)
        for col, label in zip(columns, labels, strict=False):
            self.tree.heading(col, text=label)
            self.tree.column(col, width=240, stretch=True)
        self.tree.heading("status", text=t("cmp.col.status"))
        self.tree.column("status", width=150, stretch=False)
        needle = self.filter.get().strip().lower()
        only_diff = bool(self.only_diff.get())
        for section in comparison.sections:
            counts = section.counts()
            title = t(
                "cmp.section_summary",
                title=t(section_title(section.id)),
                different=counts["different"] + counts["missing"],
                same=counts["same"],
                hidden=section.hidden,
            )
            parent = self.tree.insert("", "end", text=title, open=True, tags=("section",))
            for row in section.rows:
                if only_diff and not row.differs:
                    continue
                cells = display_values(row)
                if (
                    needle
                    and needle not in row.key.lower()
                    and not any(needle in c.lower() for c in cells)
                ):
                    continue
                values = [c.replace("\n", ", ") or "—" for c in cells]
                values.append(f"{SYMBOL[row.status]} {status_text(row.status)}")
                self.tree.insert(parent, "end", text=row.key, values=values, tags=(row.status,))
        self.status.configure(text=t("cmp.total", count=comparison.differences))

    def _copy(self, _event: Any = None) -> str:
        lines = []
        for item in self.tree.selection():
            values = [str(v) for v in self.tree.item(item, "values")]
            lines.append("\t".join([self.tree.item(item, "text"), *values]))
        if lines:
            self.clipboard_clear()
            self.clipboard_append("\n".join(lines))
        return "break"

    # -- export ----------------------------------------------------------------------
    def export(self) -> None:
        if self.comparison is None or self.profile is None:
            return
        initial = default_output_folder(self.profile)
        chosen = filedialog.askdirectory(parent=self, initialdir=str(initial))
        if not chosen:
            return
        report = to_report(
            self.comparison,
            only_differences=bool(self.only_diff.get()),
            host=self.profile.host,
            profile_name=self.profile.name,
        )
        try:
            paths = write(report, Path(chosen))
        except OSError as exc:
            self.status.configure(text=t("cmp.failed", detail=str(exc)))
            return
        self.status.configure(text="\n".join(t("report.saved", path=str(p)) for p in paths))
