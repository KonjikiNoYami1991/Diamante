"""Doctor tab (CustomTkinter). Read-only.

Findings are grouped by severity, written in words ("CRITICAL", "WARNING"...), not only
by colour; the explanation of the selected finding is shown below the table.
"""

from __future__ import annotations

from tkinter import filedialog, ttk
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.gui import themes
from diamante.gui.util import run_in_background
from diamante.modules.doctor.model import SECTIONS, DoctorReport, Finding, Severity
from diamante.modules.doctor.runner import run_doctor
from diamante.modules.queue.gui import _style_tree

COLUMNS = (("check", 220), ("subject", 260), ("detail", 460))
TAGS = {Severity.CRITICAL: "critical", Severity.WARNING: "warning"}


class DoctorTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile: Profile | None = app.current
        self._busy = False
        self.report: DoctorReport | None = None
        self.items: dict[str, Finding] = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        form = ctk.CTkFrame(self, fg_color="transparent")
        form.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        admin = bool(self.profile and self.profile.use_admin)
        self.section_vars = {}
        for section in SECTIONS:
            var = ctk.BooleanVar(value=admin or section in ("cert", "dns"))
            box = ctk.CTkCheckBox(form, text=t(f"doc.section.{section}"), variable=var)
            if not admin and section in ("directory", "access"):
                box.configure(state="disabled")
            box.pack(side="left", padx=(0, 10))
            self.section_vars[section] = var

        dns = ctk.CTkFrame(self, fg_color="transparent")
        dns.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        ctk.CTkLabel(dns, text=t("doc.domains")).pack(side="left", padx=(0, 4))
        self.domains = ctk.CTkEntry(dns, width=260, placeholder_text="example.org")
        self.domains.pack(side="left")
        ctk.CTkLabel(dns, text=t("doc.selectors")).pack(side="left", padx=(12, 4))
        self.selectors = ctk.CTkEntry(dns, width=240, placeholder_text="selector, example.org:sel")
        self.selectors.pack(side="left")
        if self.profile and self.profile.dkim_selectors:
            self.selectors.insert(0, ", ".join(self.profile.dkim_selectors))
        ctk.CTkButton(dns, text=t("doc.save_selectors"), command=self.save_selectors).pack(
            side="left", padx=6
        )

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", pady=(0, 4))
        self.run_btn = ctk.CTkButton(bar, text=t("doc.run"), command=self.run)
        self.run_btn.pack(side="left")
        self.problems_only = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            bar, text=t("doc.problems_only"), variable=self.problems_only, command=self.render
        ).pack(side="left", padx=(12, 0))
        self.export_btn = ctk.CTkButton(
            bar, text=t("doc.export"), command=self.export, state="disabled"
        )
        self.export_btn.pack(side="left", padx=(12, 0))
        self.status = ctk.CTkLabel(bar, text="")
        self.status.pack(side="left", padx=10)

        holder = ctk.CTkFrame(self)
        holder.grid(row=3, column=0, sticky="nsew")
        holder.grid_columnconfigure(0, weight=1)
        holder.grid_rowconfigure(0, weight=1)
        _style_tree(self)
        self.tree = ttk.Treeview(
            holder, columns=[c for c, _ in COLUMNS], show="tree headings", selectmode="browse"
        )
        self.tree.heading("#0", text=t("doc.col.severity"))
        self.tree.column("#0", width=170, stretch=False)
        for col, width in COLUMNS:
            self.tree.heading(col, text=t(f"doc.col.{col}"))
            self.tree.column(col, width=width, stretch=col == "detail")
        self.tree.tag_configure("critical", foreground=themes.DANGER)
        self.tree.tag_configure("warning", foreground=themes.WARNING)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._explain())
        scroll_y = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll_y.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")

        self.why = ctk.CTkTextbox(self, height=90, wrap="word")
        self.why.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        self.why.insert("1.0", t("doc.select_hint"))
        self.why.configure(state="disabled")

    # ------------------------------------------------------------------ actions
    def _selector_list(self) -> list[str]:
        return [s.strip() for s in self.selectors.get().split(",") if s.strip()]

    def save_selectors(self) -> None:
        if self.profile is None:
            return
        try:
            updated = Profile.model_validate(
                {**self.profile.model_dump(), "dkim_selectors": self._selector_list()}
            )
            ProfileStore().update(updated)
        except (ValueError, ConfigError) as exc:
            self.status.configure(text=str(exc).splitlines()[0])
            return
        self.profile = updated
        self.status.configure(text=t("doc.selectors_saved"))

    def run(self) -> None:
        if self._busy or self.profile is None:
            return
        sections = tuple(s for s, var in self.section_vars.items() if var.get())
        if not sections:
            self.status.configure(text=t("doc.need_section"))
            return
        domains = [d.strip() for d in self.domains.get().replace(";", ",").split(",") if d.strip()]
        try:
            selectors = Profile.model_validate(
                {**self.profile.model_dump(), "dkim_selectors": self._selector_list()}
            ).dkim_selectors
        except ValueError as exc:
            self.status.configure(text=str(exc).splitlines()[0])
            return
        profile = self.profile
        password = ""
        if {"directory", "access"} & set(sections) or ("dns" in sections and not domains):
            try:  # keyring on the Tk thread
                password = secrets.require_password(profile.id)
            except DiamanteError as exc:
                self.status.configure(text=str(exc))
                return
        self._busy = True
        self.run_btn.configure(state="disabled")
        self.status.configure(text=t("doc.running"))

        def work() -> DoctorReport:
            return run_doctor(
                profile,
                lambda: password,
                sections=sections,
                domains=domains or None,
                dkim_selectors=selectors,
            )

        run_in_background(self, work, self._done)

    def _done(self, result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        self._busy = False
        self.run_btn.configure(state="normal")
        if error is not None:
            self.status.configure(text=t("doc.failed", detail=str(redact(str(error)))))
            return
        self.report = result
        self.export_btn.configure(state="normal")
        self.render()

    def export(self) -> None:
        if self.report is None or self.profile is None:
            return
        from diamante.modules.audit_reports import default_output_folder
        from diamante.modules.audit_reports.writers import write
        from diamante.modules.doctor.export import to_report

        folder = filedialog.askdirectory(initialdir=str(default_output_folder(self.profile)))
        if not folder:
            return
        from pathlib import Path

        try:
            paths = write(
                to_report(self.report, host=self.profile.host, profile_name=self.profile.name),
                Path(folder),
            )
        except OSError as exc:
            self.status.configure(text=t("report.write_failed", detail=str(exc)))
            return
        self.status.configure(text=t("report.saved", path=", ".join(p.name for p in paths)))

    # ------------------------------------------------------------------ rendering
    def render(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        report = self.report
        if report is None:
            return
        findings = report.problems() if self.problems_only.get() else report.findings
        for severity in sorted(Severity, reverse=True):
            group = [f for f in report.sorted() if f.severity is severity and f in findings]
            if not group:
                continue
            parent = self.tree.insert(
                "",
                "end",
                text=f"{severity.label} ({len(group)})",
                open=severity >= Severity.WARNING,
            )
            for f in group:
                item = self.tree.insert(
                    parent,
                    "end",
                    text=severity.label,
                    values=(t(f"doc.check.{f.check}"), f.subject, f.detail),
                    tags=(TAGS[severity],) if severity in TAGS else (),
                )
                self.items[item] = f
        text = t(
            "doc.summary",
            critical=report.count(Severity.CRITICAL),
            warning=report.count(Severity.WARNING),
            info=report.count(Severity.INFO),
            ok=report.count(Severity.OK),
        )
        extra = [t(n) for n in report.notes] + [
            t("doc.not_checked", detail=e) for e in report.errors
        ]
        self.status.configure(text=" — ".join([text, *extra]))

    def _explain(self) -> None:
        selected = self.tree.selection()
        finding = self.items.get(selected[0]) if selected else None
        self.why.configure(state="normal")
        self.why.delete("1.0", "end")
        if finding is None:
            self.why.insert("1.0", t("doc.select_hint"))
        else:
            self.why.insert("1.0", f"{finding.detail}\n\n{finding.explanation}")
        self.why.configure(state="disabled")
