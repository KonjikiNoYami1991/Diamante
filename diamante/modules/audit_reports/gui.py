"""Audit reports tab (CustomTkinter). Read-only: it only reads the directory."""

from __future__ import annotations

import queue
import threading
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.modules.audit_reports import default_output_folder
from diamante.modules.audit_reports.collectors import DEFAULT_INACTIVE_DAYS, REPORTS, run_report
from diamante.modules.audit_reports.model import Cancelled, Report, RunControl
from diamante.modules.audit_reports.writers import write

POLL_MS = 150


class ReportsTab(ctk.CTkFrame):
    """Pick a report and its parameters, generate it in a worker thread, save XLSX/PDF."""

    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._control: RunControl | None = None
        self._events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.grid_columnconfigure(1, weight=1)

        self.names = {t(f"report.{r}.title"): r for r in REPORTS}
        row = 0
        ctk.CTkLabel(self, text=t("report.choose")).grid(row=row, column=0, sticky="w", pady=4)
        self.kind = ctk.StringVar(value=next(iter(self.names)))
        ctk.CTkOptionMenu(
            self, values=list(self.names), variable=self.kind, command=self._on_kind
        ).grid(row=row, column=1, sticky="w", pady=4)
        row += 1
        self.description = ctk.CTkLabel(self, text="", justify="left", wraplength=640)
        self.description.grid(row=row, column=0, columnspan=3, sticky="w", pady=(0, 8))

        row += 1
        ctk.CTkLabel(self, text=t("report.param.domain")).grid(row=row, column=0, sticky="w")
        self.domain = ctk.CTkEntry(self, placeholder_text=t("report.all_domains"), width=280)
        self.domain.grid(row=row, column=1, sticky="w", pady=4)
        row += 1
        self.days_label = ctk.CTkLabel(self, text=t("report.param.days"))
        self.days_label.grid(row=row, column=0, sticky="w")
        self.days = ctk.CTkEntry(self, width=80)
        self.days.insert(0, str(DEFAULT_INACTIVE_DAYS))
        self.days.grid(row=row, column=1, sticky="w", pady=4)
        row += 1
        self.mailboxes = ctk.BooleanVar(value=False)
        self.mailboxes_box = ctk.CTkCheckBox(
            self, text=t("report.param.include_mailboxes"), variable=self.mailboxes
        )
        self.mailboxes_box.grid(row=row, column=1, sticky="w", pady=4)

        row += 1
        ctk.CTkLabel(self, text=t("report.formats")).grid(row=row, column=0, sticky="w")
        fmt = ctk.CTkFrame(self, fg_color="transparent")
        fmt.grid(row=row, column=1, sticky="w", pady=4)
        self.xlsx = ctk.BooleanVar(value=True)
        self.pdf = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(fmt, text="XLSX", variable=self.xlsx).pack(side="left")
        ctk.CTkCheckBox(fmt, text="PDF", variable=self.pdf).pack(side="left", padx=12)

        row += 1
        ctk.CTkLabel(self, text=t("report.output")).grid(row=row, column=0, sticky="w")
        self.folder = ctk.CTkEntry(self)
        self.folder.insert(0, str(default_output_folder(self.profile)) if self.profile else "")
        self.folder.grid(row=row, column=1, sticky="ew", pady=4)
        ctk.CTkButton(self, text=t("report.browse"), width=90, command=self._browse).grid(
            row=row, column=2, padx=(6, 0)
        )

        row += 1
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(10, 4))
        self.generate_btn = ctk.CTkButton(bar, text=t("report.generate"), command=self.generate)
        self.generate_btn.pack(side="left")
        self.cancel_btn = ctk.CTkButton(
            bar, text=t("report.cancel"), command=self.cancel, state="disabled"
        )
        self.cancel_btn.pack(side="left", padx=8)
        row += 1
        self.progress = ctk.CTkProgressBar(self)
        self.progress.set(0)
        self.progress.grid(row=row, column=0, columnspan=3, sticky="ew", pady=4)
        row += 1
        self.status = ctk.CTkLabel(self, text=t("report.privacy"), justify="left", wraplength=640)
        self.status.grid(row=row, column=0, columnspan=3, sticky="w", pady=4)
        self._on_kind(self.kind.get())

    # -- parameters ----------------------------------------------------------
    @property
    def report_id(self) -> str:
        return self.names[self.kind.get()]

    def _on_kind(self, _value: str) -> None:
        rid = self.report_id
        self.description.configure(text=t(f"report.{rid}.description"))
        self.days.configure(state="normal" if rid == "inactive" else "disabled")
        self.mailboxes_box.configure(state="normal" if rid == "grants" else "disabled")

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.folder.get() or None)
        if chosen:
            self.folder.delete(0, "end")
            self.folder.insert(0, chosen)

    def _params(self) -> dict[str, Any] | None:
        params: dict[str, Any] = {"domain": self.domain.get().strip() or None}
        if self.report_id == "inactive":
            try:
                params["days"] = int(self.days.get())
                if params["days"] < 1:
                    raise ValueError
            except ValueError:
                self.status.configure(text=t("report.bad_days"))
                return None
        if self.report_id == "grants":
            params["include_mailboxes"] = bool(self.mailboxes.get())
        return params

    # -- run -----------------------------------------------------------------
    def generate(self) -> None:
        if self._control is not None or self.profile is None:
            return
        params = self._params()
        formats = tuple(f for f, on in (("xlsx", self.xlsx.get()), ("pdf", self.pdf.get())) if on)
        if params is None:
            return
        if not formats:
            self.status.configure(text=t("report.no_format"))
            return
        folder = Path(self.folder.get().strip() or default_output_folder(self.profile))
        profile, rid = self.profile, self.report_id
        # Read the password on the Tk thread (keyring backends may not be thread-safe).
        try:
            password = secrets.require_password(profile.id)
        except DiamanteError as exc:
            self.status.configure(text=str(exc))
            return
        control = RunControl(progress=lambda d, n, i: self._events.put(("progress", (d, n, i))))
        self._control = control
        self.generate_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.progress.set(0)
        self.status.configure(text=t("report.running"))

        def work() -> None:
            try:
                report = run_report(rid, profile, lambda: password, control=control, **params)
                self._events.put(("progress", (1, 1, t("report.writing"))))
                self._events.put(("done", (report, write(report, folder, formats))))
            except Cancelled:
                self._events.put(("cancelled", None))
            except Exception as exc:  # reported to the UI, never swallowed
                self._events.put(("error", exc))

        threading.Thread(target=work, daemon=True, name="diamante-report").start()
        self.after(POLL_MS, self._poll)

    def cancel(self) -> None:
        if self._control is not None:
            self._control.cancel()
            self.status.configure(text=t("report.cancelling"))

    def _poll(self) -> None:
        if not self.winfo_exists():
            return
        finished = False
        while True:
            try:
                kind, payload = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                done, total, item = payload
                self.progress.set(done / total if total else 0)
                self.status.configure(text=t("report.progress", done=done, total=total, item=item))
            else:
                finished = True
                self._finish(kind, payload)
        if not finished:
            self.after(POLL_MS, self._poll)

    def _finish(self, kind: str, payload: Any) -> None:
        self._control = None
        self.generate_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        if kind == "done":
            report, paths = payload
            self.progress.set(1)
            self.status.configure(text=self._summary(report, paths))
            if hasattr(self.app, "log_line"):
                for path in paths:
                    self.app.log_line(t("report.saved", path=str(path)))
        elif kind == "cancelled":
            self.progress.set(0)
            self.status.configure(text=t("report.cancelled"))
        else:
            self.progress.set(0)
            self.status.configure(text=t("report.failed", detail=str(redact(str(payload)))))

    @staticmethod
    def _summary(report: Report, paths: list[Path]) -> str:
        lines = [f"{t(tb.name_key)}: {len(tb.rows)}" for tb in report.tables]
        lines += [t("report.saved", path=str(p)) for p in paths]
        return "\n".join(lines)
