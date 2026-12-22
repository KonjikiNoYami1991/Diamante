"""Doctor page (Qt). Read-only.

Findings are grouped by severity, written in words ("CRITICAL", "WARNING"...) and
coloured; the explanation of the selected finding is shown under the table. Right-click
an account or list to open it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QSplitter,
    QVBoxLayout,
)

from diamante.core.errors import ConfigError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.modules.doctor.model import SECTIONS, DoctorReport, Finding, Severity
from diamante.modules.doctor.runner import run_doctor
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    add_group,
    fit_columns,
    item_data,
    make_tree,
    set_tree_menu,
)
from diamante.qt.widgets import ReadOnlyText, add_row

COLUMNS = ("severity", "check", "subject", "detail")
MARKS = {Severity.CRITICAL: "danger", Severity.WARNING: "warning"}
STATUS = {Severity.CRITICAL: "danger", Severity.WARNING: "warning"}


class DoctorPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "doc.title")
        self.report: DoctorReport | None = None
        admin = bool(self.profile and self.profile.use_admin)

        box = QGroupBox(t("doc.what"))
        form = QFormLayout(box)
        sections = QHBoxLayout()
        self.section_boxes: dict[str, QCheckBox] = {}
        for section in SECTIONS:
            check = QCheckBox(t(f"doc.section.{section}"))
            check.setChecked(admin or section in ("cert", "dns"))
            if not admin and section in ("directory", "access"):
                check.setEnabled(False)
            sections.addWidget(check)
            self.section_boxes[section] = check
        sections.addStretch(1)
        form.addRow(t("doc.sections"), sections)
        self.domains = QLineEdit()
        self.domains.setPlaceholderText("example.org, example.net")
        add_row(form, t("doc.domains"), self.domains)
        selectors_row = QHBoxLayout()
        self.selectors = QLineEdit()
        self.selectors.setPlaceholderText("selector, example.org:sel")
        self.selectors.setAccessibleName(t("doc.selectors").rstrip(":"))
        if self.profile and self.profile.dkim_selectors:
            self.selectors.setText(", ".join(self.profile.dkim_selectors))
        selectors_row.addWidget(self.selectors, 1)
        selectors_row.addWidget(self.button("doc.save_selectors", self.save_selectors, busy=False))
        form.addRow(t("doc.selectors"), selectors_row)
        dns_row = QHBoxLayout()
        self.dns_servers = QLineEdit()
        self.dns_servers.setPlaceholderText(t("doc.dns_servers_hint"))
        self.dns_servers.setAccessibleName(t("doc.dns_servers").rstrip(":"))
        if self.profile and self.profile.dns_servers:
            self.dns_servers.setText(", ".join(self.profile.dns_servers))
        dns_row.addWidget(self.dns_servers, 1)
        save_dns = self.button("doc.save_selectors", self.save_dns_servers, busy=False)
        save_dns.setAccessibleName(t("doc.save_dns_servers"))
        dns_row.addWidget(save_dns)
        form.addRow(t("doc.dns_servers"), dns_row)
        self.root.addWidget(box)
        self.add_scope_note()

        self.run_btn = self.primary(self.button("doc.run", self.run))
        self.problems_only = QCheckBox(t("doc.problems_only"))
        self.problems_only.toggled.connect(lambda _c: self.render())
        self.export_btn = self.button("doc.export", self.export)
        self.root.addLayout(self.row(self.run_btn, self.problems_only, self.export_btn))

        split = QSplitter(Qt.Orientation.Vertical)
        self.tree = make_tree([t(f"doc.col.{c}") for c in COLUMNS], empty=t("empty.doctor"))
        self.tree.setRootIsDecorated(True)
        self.tree.setAccessibleName(t("doc.title"))
        self.tree.itemSelectionChanged.connect(self.explain)
        set_tree_menu(self.tree, self._menu)
        split.addWidget(self.tree)
        why_box = QGroupBox(t("doc.why"))
        why_layout = QVBoxLayout(why_box)
        self.why = ReadOnlyText(wrap=True, prose=True)
        self.why.setAccessibleName(t("doc.why"))
        self.why.setPlaceholderText(t("doc.select_hint"))
        why_layout.addWidget(self.why)
        split.addWidget(why_box)
        split.setSizes([420, 140])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.status)
        self.update_buttons()

    def update_buttons(self) -> None:
        self.run_btn.setEnabled(not self.busy)
        self.export_btn.setEnabled(not self.busy and self.report is not None)

    def set_busy(self, busy: bool, text: str = "") -> None:
        super().set_busy(busy, text)
        self.update_buttons()

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.doctor"), self.run)]

    # -- actions -----------------------------------------------------------------
    def selector_list(self) -> list[str]:
        return [s.strip() for s in self.selectors.text().split(",") if s.strip()]

    def save_selectors(self) -> None:
        if self.profile is None:
            return
        try:
            updated = Profile.model_validate(
                {**self.profile.model_dump(), "dkim_selectors": self.selector_list()}
            )
            ProfileStore().update(updated)
        except (ValueError, ConfigError) as exc:
            self.status.set("danger", str(exc).splitlines()[0])
            return
        self.profile = updated
        self.status.set("ok", t("doc.selectors_saved"))

    def dns_server_list(self) -> list[str]:
        return [s.strip() for s in self.dns_servers.text().split(",") if s.strip()]

    def save_dns_servers(self) -> None:
        if self.profile is None:
            return
        try:
            updated = Profile.model_validate(
                {**self.profile.model_dump(), "dns_servers": self.dns_server_list()}
            )
            ProfileStore().update(updated)
        except (ValueError, ConfigError) as exc:
            self.status.set("danger", str(exc).splitlines()[0])
            return
        self.profile = updated
        self.status.set("ok", t("doc.dns_servers_saved"))

    def run(self) -> None:
        if self.busy or self.profile is None:
            return
        sections = tuple(s for s, box in self.section_boxes.items() if box.isChecked())
        if not sections:
            self.status.set("warning", t("doc.need_section"))
            return
        domains = [d.strip() for d in self.domains.text().replace(";", ",").split(",") if d.strip()]
        try:
            checked = Profile.model_validate(
                {
                    **self.profile.model_dump(),
                    "dkim_selectors": self.selector_list(),
                    "dns_servers": self.dns_server_list(),
                }
            )
        except ValueError as exc:
            self.status.set("warning", str(exc).splitlines()[0])
            return
        selectors, servers = checked.dkim_selectors, checked.dns_servers
        profile = self.profile
        password: Any = lambda: ""  # noqa: E731 - DNS and certificates need no login
        if {"directory", "access"} & set(sections) or ("dns" in sections and not domains):
            password = self.guard(self.password)
            if password is None:
                return

        def work() -> DoctorReport:
            return run_doctor(
                profile,
                password,
                sections=sections,
                domains=domains or None,
                dkim_selectors=selectors,
                dns_servers=servers,
            )

        self.start(work, self.show, text=t("doc.running"), failed_key="doc.failed")

    def show(self, report: DoctorReport) -> None:
        self.report = report
        self.render()
        self.update_buttons()

    def export(self) -> None:
        if self.report is None or self.profile is None:
            return
        from diamante.modules.audit_reports import default_output_folder

        folder = QFileDialog.getExistingDirectory(
            self, t("doc.export"), str(default_output_folder(self.profile))
        )
        if folder:
            self.export_to(Path(folder))

    def export_to(self, folder: Path) -> list[Path]:
        from diamante.modules.audit_reports.writers import write
        from diamante.modules.doctor.export import to_report

        assert self.report is not None and self.profile is not None
        try:
            paths = write(
                to_report(self.report, host=self.profile.host, profile_name=self.profile.name),
                folder,
            )
        except OSError as exc:
            self.status.set("danger", t("report.write_failed", detail=str(exc)))
            return []
        self.status.set("ok", t("report.saved", path=", ".join(p.name for p in paths)))
        return paths

    # -- rendering ---------------------------------------------------------------
    def render(self) -> None:
        self.tree.clear()
        report = self.report
        if report is None:
            return
        findings = report.problems() if self.problems_only.isChecked() else report.findings
        for severity in sorted(Severity, reverse=True):
            group = [f for f in report.sorted() if f.severity is severity and f in findings]
            rows = [
                (
                    (severity.label, t(f"doc.check.{f.check}"), f.subject, f.detail),
                    f,
                    MARKS.get(severity),
                )
                for f in group
            ]
            add_group(self.tree, severity.label, rows, expanded=severity >= Severity.WARNING)
        fit_columns(self.tree)
        text = t(
            "doc.summary",
            critical=report.count(Severity.CRITICAL),
            warning=report.count(Severity.WARNING),
            info=report.count(Severity.INFO),
            ok=report.count(Severity.OK),
        )
        extra = report.note_texts() + [t("doc.not_checked", detail=e) for e in report.errors]
        worst = max((f.severity for f in report.findings), default=Severity.OK)
        kind = STATUS.get(worst, "ok")
        if report.errors and kind == "ok":
            kind = "warning"
        self.status.set(kind, " — ".join([text, *extra]))

    def selected_finding(self) -> Finding | None:
        items = self.tree.selectedItems()
        data = item_data(items[0]) if items else None
        return data if isinstance(data, Finding) else None

    def explain(self) -> None:
        finding = self.selected_finding()
        if finding is None:
            self.why.clear()
        else:
            self.why.set_lines([finding.detail, "", finding.explanation])

    def _menu(self) -> list[MenuEntry]:
        finding = self.selected_finding()
        if finding is None or "@" not in finding.subject:
            return []
        subject = finding.subject
        entries: list[MenuEntry] = []
        openers = getattr(self.app, "openers", {})
        if "account" in openers:
            entries.append(
                (t("qt.open_account"), lambda: self.app.open_object("account", subject), False)
            )
        if "whohas" in openers:
            entries.append(
                (t("find.who_has_access"), lambda: self.app.open_object("whohas", subject), False)
            )
        return entries
