"""Audit reports page (Qt). Read-only: it only reads the directory.

Pick a report and its parameters, generate it in a worker thread (progress bar, cancel),
save XLSX/PDF. The result lists the tables and the files written, with a button to open
the folder.
"""

from __future__ import annotations

import queue
from pathlib import Path
from typing import Any

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QProgressBar,
    QSpinBox,
    QVBoxLayout,
)

from diamante.core.i18n import t
from diamante.modules.audit_reports import default_output_folder
from diamante.modules.audit_reports.collectors import DEFAULT_INACTIVE_DAYS, REPORTS, run_report
from diamante.modules.audit_reports.model import Cancelled, Report, RunControl
from diamante.modules.audit_reports.writers import write
from diamante.qt.page import ModulePage, fit_columns, make_tree, tree_item
from diamante.qt.widgets import add_row, muted
from diamante.qt.worker import run_in_background

POLL_MS = 150


class ReportsPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "report.module_title")
        self.control: RunControl | None = None
        self.events: queue.Queue[tuple[int, int, str]] = queue.Queue()
        self.paths: list[Path] = []

        box = QGroupBox(t("report.settings"))
        form = QFormLayout(box)
        self.form = form
        self.kind = QComboBox()
        for rid in REPORTS:
            self.kind.addItem(t(f"report.{rid}.title"), rid)
        self.kind.currentIndexChanged.connect(lambda _i: self.on_kind())
        add_row(form, t("report.choose"), self.kind)
        self.description = muted("")
        form.addRow(self.description)
        self.domain = QLineEdit()
        self.domain.setPlaceholderText(t("report.all_domains"))
        self.domain.setMaximumWidth(360)  # a domain name, not a whole line
        add_row(form, t("report.param.domain"), self.domain)
        self.days = QSpinBox()
        self.days.setRange(1, 3650)
        self.days.setValue(DEFAULT_INACTIVE_DAYS)
        self.days.setMaximumWidth(120)
        add_row(form, t("report.param.days"), self.days)
        self.mailboxes = QCheckBox(t("report.param.include_mailboxes"))
        form.addRow("", self.mailboxes)
        formats = QHBoxLayout()
        self.xlsx = QCheckBox("XLSX")
        self.pdf = QCheckBox("PDF")
        for check in (self.xlsx, self.pdf):
            check.setChecked(True)
            formats.addWidget(check)
        formats.addStretch(1)
        form.addRow(t("report.formats"), formats)
        out_row = QHBoxLayout()
        self.folder = QLineEdit(str(default_output_folder(self.profile)) if self.profile else "")
        self.folder.setAccessibleName(t("report.output").rstrip(":"))
        out_row.addWidget(self.folder, 1)
        out_row.addWidget(self.button("report.browse", self.browse, busy=False))
        form.addRow(t("report.output"), out_row)
        self.root.addWidget(box)
        self.add_scope_note()

        self.generate_btn = self.primary(self.button("report.generate", self.generate, busy=False))
        self.cancel_btn = self.button("report.cancel", self.cancel, busy=False)
        self.open_btn = self.button("report.open_folder", self.open_folder, busy=False)
        privacy = muted(t("report.privacy"))
        privacy.setWordWrap(False)
        self.root.addLayout(self.row(self.generate_btn, self.cancel_btn, self.open_btn, privacy))
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(True)
        self.progress.setAccessibleName(t("report.progress_name"))
        self.progress.setVisible(False)  # shown from the first Generate
        self.root.addWidget(self.progress)
        # the last report (its tables and files): hidden until there is one
        self.result_box = QGroupBox(t("report.last"))
        result_layout = QVBoxLayout(self.result_box)
        self.result = make_tree([t("report.col.item"), t("report.col.value")])
        self.result.setAccessibleName(t("report.last"))
        result_layout.addWidget(self.result)
        self.result_box.setVisible(False)
        self.root.addWidget(self.result_box, 1)
        self.root.addStretch(0)  # takes the space while the box is hidden
        self.root.addWidget(self.status)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.on_kind()
        self.update_buttons()

    @property
    def report_id(self) -> str:
        return str(self.kind.currentData())

    def on_kind(self) -> None:
        rid = self.report_id
        self.description.setText(t(f"report.{rid}.description"))
        # a parameter that does not apply to the report is hidden, not just disabled
        self.form.setRowVisible(self.days, rid == "inactive")
        self.form.setRowVisible(self.mailboxes, rid == "grants")

    def update_buttons(self) -> None:
        running = self.control is not None
        self.generate_btn.setEnabled(not running)
        self.cancel_btn.setEnabled(running)
        self.open_btn.setEnabled(not running and bool(self.paths))

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.report"), self.kind.setFocus)]

    def browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, t("report.output"), self.folder.text())
        if chosen:
            self.folder.setText(chosen)

    def open_folder(self) -> None:
        if self.paths:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.paths[0].parent)))

    def params(self) -> dict[str, Any]:
        params: dict[str, Any] = {"domain": self.domain.text().strip() or None}
        if self.report_id == "inactive":
            params["days"] = self.days.value()
        if self.report_id == "grants":
            params["include_mailboxes"] = self.mailboxes.isChecked()
        return params

    # -- run ---------------------------------------------------------------------
    def generate(self) -> None:
        if self.control is not None or self.profile is None:
            return
        formats = tuple(f for f, box in (("xlsx", self.xlsx), ("pdf", self.pdf)) if box.isChecked())
        if not formats:
            self.status.set("warning", t("report.no_format"))
            return
        folder = Path(self.folder.text().strip() or default_output_folder(self.profile))
        profile, rid, params = self.profile, self.report_id, self.params()
        password = self.guard(self.password)
        if password is None:
            return
        control = RunControl(progress=lambda d, n, i: self.events.put((d, n, i)))
        self.control = control
        self.paths = []
        self.result.clear()
        self.result_box.setVisible(False)
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.update_buttons()
        self.status.set("busy", t("report.running"))

        def work() -> tuple[Report, list[Path]]:
            report = run_report(rid, profile, password, control=control, **params)
            control.step(1, 1, t("report.writing"))
            return report, write(report, folder, formats)

        self.timer.start(POLL_MS)
        run_in_background(self, work, self.finished)

    def cancel(self) -> None:
        if self.control is not None:
            self.control.cancel()
            self.status.set("busy", t("report.cancelling"))

    def poll(self) -> None:
        last = None
        while True:
            try:
                last = self.events.get_nowait()
            except queue.Empty:
                break
        if last is not None:
            done, total, item = last
            self.progress.setValue(int(1000 * done / total) if total else 0)
            self.status.set("busy", t("report.progress", done=done, total=total, item=item))

    def finished(self, result: Any, error: BaseException | None) -> None:
        self.timer.stop()
        self.control = None
        if isinstance(error, Cancelled):
            self.progress.setVisible(False)
            self.status.set("info", t("report.cancelled"))
        elif error is not None:
            from diamante.core.redact import redact

            self.progress.setVisible(False)
            self.status.set("danger", t("report.failed", detail=str(redact(str(error)))))
        else:
            self.show(*result)
        self.update_buttons()

    def show(self, report: Report, paths: list[Path]) -> None:
        self.paths = list(paths)
        self.progress.setValue(1000)
        self.result.clear()
        for table in report.tables:
            self.result.addTopLevelItem(tree_item((t(table.name_key), len(table.rows))))
        for path in paths:
            self.result.addTopLevelItem(tree_item((t("report.file"), str(path)), path))
            self.log(t("report.saved", path=str(path)))
        fit_columns(self.result, max_width=520)
        self.result_box.setVisible(True)
        self.status.set("ok", t("report.done", count=len(paths)))
        self.update_buttons()

    def shutdown(self) -> None:
        self.cancel()
