"""Bulk page (Qt): Align, Clone and CSV, each in its own tab.

Reading and planning run in the background (read-only calls). The plans are shown in
full; "Apply" asks for confirmation (every step of every plan) and runs them, or records
a dry run. Passwords are read from the keyring on the GUI thread.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.writes import PlannedChange
from diamante.modules.accounts import plans
from diamante.modules.bulk import align, clone, csvbulk
from diamante.modules.bulk.align import ALL, Pick, Sessions, Snapshot, Target
from diamante.modules.compare import words
from diamante.modules.compare.diff import SECTION_ATTRS, digest_key
from diamante.modules.compare.export import section_title, status_text
from diamante.qt import confirm, theme
from diamante.qt.outline import Line, OutlineView
from diamante.qt.page import ModulePage, make_tree
from diamante.qt.plans import step_lines
from diamante.qt.widgets import StatusLabel
from diamante.qt.worker import run_in_background

SYMBOL = {"same": "=", "different": "≠", "missing": "±"}
PICK = Qt.ItemDataRole.UserRole

Pending = list[tuple[Profile, plans.Plan]]


def plan_lines(pending: Pending, errors: list[str]) -> list[str]:
    lines: list[str] = []
    for _profile, plan in pending:
        title, *rest = plan.as_change().describe(max_lines=1000)
        lines += [title, *(f"  {line}" for line in rest)]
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


class PlanPanel(QWidget):
    """The plans to apply, the dry-run switch and the Apply button of one tab."""

    def __init__(self, owner: BulkPage) -> None:
        super().__init__()
        self.owner = owner
        self.pending: Pending = []
        self.after_apply: Callable[[], None] | None = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.dry_run = QCheckBox(t("write.dry_run"))
        self.dry_run.setChecked(True)
        self.apply_btn = QPushButton(t("bulk.apply"))
        self.apply_btn.setProperty("role", "danger")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(lambda _c=False: self.apply())
        self.status = StatusLabel()
        group = QGroupBox(t("bulk.plans_title"))
        inner = QVBoxLayout(group)
        self.box = OutlineView()
        self.box.setAccessibleName(t("bulk.plans_title"))
        self.box.setPlaceholderText(t("bulk.plan_empty"))
        inner.addWidget(self.box, 1)
        # Dry run and Apply under the plan they act on
        inner.addLayout(owner.row(self.dry_run, self.apply_btn, self.status))
        box.addWidget(group, 1)

    def show_plans(self, pending: Pending, errors: list[str]) -> None:
        self.pending = [(p, plan) for p, plan in pending if plan.steps]
        self.box.set_lines(plan_lines(pending, errors))
        self.apply_btn.setEnabled(bool(self.pending))
        if self.pending:
            self.status.set("info", t("bulk.planned", count=len(self.pending)))
        else:
            self.status.set("info", t("account.nothing_to_do"))

    def apply(self) -> None:
        if not self.pending or self.owner.busy:
            return
        dry_run = self.dry_run.isChecked()
        if not dry_run:
            for profile in {p.id: p for p, _plan in self.pending}.values():
                if not profile.write_mode_enabled:
                    self.status.set("warning", t("write.disabled", name=profile.name))
                    return
        if not confirm.ask_confirmation(self, combined_change(self.pending), dry_run=dry_run):
            return
        try:
            password = self.owner.passwords([p for p, _plan in self.pending])
        except DiamanteError as exc:
            self.status.set("danger", str(exc))
            return
        pending = list(self.pending)

        def work() -> tuple[list[Line], bool]:
            lines: list[Line] = []
            failed = False
            with Sessions(password) as sessions:
                for profile, plan in pending:
                    lines.append(plan.title)
                    try:
                        client = None if dry_run else sessions.get(profile)
                        results = plans.run_plan(client, profile, plan, dry_run=dry_run)
                    except DiamanteError as exc:
                        lines.append(
                            (f"  {t('plan.result.error', error=redact(str(exc)))}", "danger")
                        )
                        failed = True
                        continue
                    lines += step_lines(results, "  ")
                    failed = failed or not plans.plan_succeeded(results)
                    lines.append("")
            return lines, failed

        def done(outcome: tuple[list[Line], bool]) -> None:
            lines, failed = outcome
            self.box.set_lines(lines)
            if failed:
                self.status.set("danger", t("bulk.some_failed"))
            else:
                self.status.set("ok", t("account.done"))
            self.pending = []
            self.apply_btn.setEnabled(False)
            self.owner.log(
                f"bulk: {len(pending)} plan(s) {'failed' if failed else 'ok'}"
                f"{tr(' (dry run)') if dry_run else ''}"
            )
            if self.after_apply is not None and not dry_run and not failed:
                self.after_apply()

        self.owner.run(self.status, work, done)


class BulkPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "bulk.title")
        self.profiles: list[Profile] = list(app.store.all()) if hasattr(app, "store") else []
        if self.profile and all(p.id != self.profile.id for p in self.profiles):
            self.profiles.insert(0, self.profile)
        self.source: Snapshot | None = None
        self.receivers: list[Snapshot] = []
        self._clone_password: str | None = None
        digest_key()  # keyring read on the GUI thread
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_align(), t("bulk.tab.align"))
        self.tabs.addTab(self._build_clone(), t("bulk.tab.clone"))
        self.tabs.addTab(self._build_csv(), t("bulk.tab.csv"))
        self.root.addWidget(self.tabs, 1)

    def quick_actions(self) -> list[tuple[str, Any]]:
        def csv() -> None:
            self.tabs.setCurrentIndex(2)
            self.open_csv()

        return [(t("qt.quick.bulk_csv"), csv)]

    # -- helpers -----------------------------------------------------------------
    def profile_menu(self, label_key: str) -> tuple[QLabel, QComboBox]:
        combo = QComboBox()
        combo.addItems([p.name for p in self.profiles])
        if self.profile is not None:
            combo.setCurrentText(self.profile.name)
        label = QLabel(t(label_key))
        label.setBuddy(combo)
        combo.setAccessibleName(t(label_key).rstrip(":"))
        combo.setHidden(len(self.profiles) < 2)  # a choice only with more than one profile
        return label, combo

    def by_name(self, name: str) -> Profile:
        for p in self.profiles:
            if p.name == name:
                return p
        raise ValueError(t("bulk.no_profile"))

    def passwords(self, profiles: list[Profile]) -> Callable[[Profile], str]:
        """Read every password now (GUI thread); the result is used by worker threads."""
        found = {p.id: secrets.require_password(p.id) for p in profiles}
        return lambda p: found[p.id]

    def run(
        self,
        status: StatusLabel,
        work: Callable[[], Any],
        done: Callable[[Any], None],
    ) -> None:
        """Like ``start`` but the outcome is shown on the tab's own status line."""
        if self.busy:
            return
        self.set_busy(True)
        status.set("busy", t("qt.working"))

        def finished(result: Any, error: BaseException | None) -> None:
            self.set_busy(False)
            if error is not None:
                status.set("danger", t("qt.failed", detail=str(redact(str(error)))))
                return
            status.clear_status()
            done(result)

        run_in_background(self, work, finished)

    def start_with(
        self,
        status: StatusLabel,
        profiles: list[Profile],
        work: Callable[[Callable[[Profile], str]], Any],
        done: Callable[[Any], None],
    ) -> None:
        if self.busy:
            return
        try:
            password = self.passwords(profiles)
        except DiamanteError as exc:
            status.set("danger", str(exc))
            return
        self.run(status, lambda: work(password), done)

    @staticmethod
    def pair(*widgets: QWidget) -> QHBoxLayout:
        """Widgets side by side at their natural width, the rest of the row empty."""
        row = QHBoxLayout()
        for w in widgets:
            row.addWidget(w)
        row.addStretch(1)
        return row

    @staticmethod
    def entry(placeholder: str, name_key: str, width: int = 240) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setAccessibleName(t(name_key).rstrip(":"))
        edit.setMinimumWidth(width)
        return edit

    # -- align -------------------------------------------------------------------
    def _build_align(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        self.kind = QComboBox()
        for k in align.KINDS:
            self.kind.addItem(t(f"bulk.kind.{k}"), k)
        kind_label = QLabel(t("cmp.kind"))
        kind_label.setBuddy(self.kind)
        src_label, self.src_profile = self.profile_menu("bulk.source")
        self.src_name = self.entry("name@example.org", "bulk.source")
        box.addLayout(self.row(kind_label, self.kind, src_label, self.src_profile, self.src_name))

        dst_label, self.dst_profile = self.profile_menu("bulk.receivers")
        self.dst_names = QPlainTextEdit()
        self.dst_names.setTabChangesFocus(True)
        self.dst_names.setMaximumHeight(70)
        self.dst_names.setMinimumWidth(320)
        self.dst_names.setAccessibleName(t("bulk.receivers").rstrip(":"))
        hint = QLabel(t("bulk.receivers_hint"))
        hint.setWordWrap(True)
        box.addLayout(self.row(dst_label, self.dst_profile, self.dst_names, hint))

        self.align_status = StatusLabel()
        self.align_status.set("info", t("bulk.pick_hint"))
        box.addLayout(
            self.row(
                self.primary(self.button("bulk.read", self.read_align)),
                self.button("bulk.plan", self.plan_align),
            )
        )
        box.addWidget(self.align_status)
        split = QSplitter(Qt.Orientation.Vertical)
        self.tree = make_tree([t("cmp.col.key")], multi=True, empty=t("empty.bulk"))
        self.tree.setRootIsDecorated(True)
        self.tree.setAccessibleName(t("bulk.tab.align"))
        split.addWidget(self.tree)
        self.align_panel = PlanPanel(self)
        self.align_panel.after_apply = self.read_align
        split.addWidget(self.align_panel)
        split.setSizes([400, 260])
        box.addWidget(split, 1)
        return tab

    def align_targets(self) -> tuple[str, Target, list[Target]]:
        kind = str(self.kind.currentData())
        source = self.src_name.text().strip()
        names = [n.strip() for n in self.dst_names.toPlainText().splitlines() if n.strip()]
        if not source or not names:
            raise ValueError(t("bulk.need_source"))
        dst = self.by_name(self.dst_profile.currentText())
        return (
            kind,
            Target(self.by_name(self.src_profile.currentText()), source),
            [Target(dst, n) for n in dict.fromkeys(names)],
        )

    def read_align(self) -> None:
        try:
            kind, source, receivers = self.align_targets()
        except ValueError as exc:
            self.align_status.set("warning", str(exc))
            return

        def work(password: Callable[[Profile], str]) -> tuple[Snapshot, list[Snapshot]]:
            with Sessions(password) as sessions:
                return align.read_all(sessions, kind, source, receivers)

        def done(result: tuple[Snapshot, list[Snapshot]]) -> None:
            self.source, self.receivers = result
            self.render_align()
            self.align_status.set("info", t("bulk.pick_hint"))

        profiles = [source.profile, *(r.profile for r in receivers)]
        self.start_with(self.align_status, profiles, work, done)

    def render_align(self) -> None:
        self.tree.clear()
        if self.source is None:
            return
        comparison = align.comparison(self.source, self.receivers)
        labels = comparison.labels()
        self.tree.setHeaderLabels([t("cmp.col.key"), *labels, t("cmp.col.status")])
        palette = theme.current()
        colours = {
            "different": QBrush(QColor(palette.danger_text)),
            "missing": QBrush(QColor(palette.warning_text)),
        }
        bold = QFont(self.tree.font())
        bold.setBold(True)
        for section in comparison.sections:
            if section.id not in align.SECTIONS[self.source.kind] or not any(
                row.differs for row in section.rows
            ):
                continue
            parent = QTreeWidgetItem(
                [t(section_title(section.id)) + " — " + t("bulk.whole_section")]
            )
            parent.setData(0, PICK, (section.id, ALL, None))
            parent.setFont(0, bold)
            self.tree.addTopLevelItem(parent)
            for row in section.rows:
                if not row.differs:
                    continue
                kind = self.source.kind
                shown = words.cells(kind, section.id, row)
                cells = [c.replace("\n", ", ") or "—" for c in shown]
                cells.append(f"{SYMBOL[row.status]} {status_text(row.status)}")
                item = QTreeWidgetItem([words.key_text(kind, section.id, row.key), *cells])
                if section.id == SECTION_ATTRS:
                    item.setToolTip(0, t("cmp.technical_tip", name=row.key))
                item.setData(0, PICK, (section.id, row.key, None))
                brush = colours.get(row.status)
                if brush is not None:
                    item.setForeground(len(cells), brush)
                parent.addChild(item)
                values = sorted({v for vs in row.values if vs for v in vs})
                if section.id == "attrs" and len(values) > 1 and not row.secret:
                    for value in values:
                        child = QTreeWidgetItem(
                            [
                                f"= {value}",
                                *["✓" if vs and value in vs else "" for vs in row.values],
                            ]
                        )
                        child.setData(0, PICK, (section.id, row.key, value))
                        item.addChild(child)
            parent.setExpanded(True)
        for c in range(self.tree.columnCount()):
            self.tree.resizeColumnToContents(c)
            self.tree.setColumnWidth(c, min(self.tree.columnWidth(c), 360))

    def selected_picks(self) -> list[Pick]:
        return [Pick(*item.data(0, PICK)) for item in self.tree.selectedItems()]

    def plan_align(self) -> None:
        source, receivers = self.source, list(self.receivers)
        if source is None:
            self.align_status.set("warning", t("bulk.read_first"))
            return
        picks = self.selected_picks()
        if not picks:
            self.align_status.set("warning", t("bulk.pick_hint"))
            return

        def work(password: Callable[[Profile], str]) -> list[align.ReceiverPlan]:
            with Sessions(password) as sessions:
                return align.plan_all(sessions, source, receivers, picks)

        def done(result: list[align.ReceiverPlan]) -> None:
            pending = [(r.target.profile, r.plan) for r in result if r.plan is not None]
            errors = [f"{r.target.name}: {r.error}" for r in result if r.plan is None]
            self.align_panel.show_plans(pending, errors)

        self.start_with(self.align_status, [r.profile for r in receivers], work, done)

    # -- clone -------------------------------------------------------------------
    def _build_clone(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        form = QFormLayout()
        src_label, self.clone_src_profile = self.profile_menu("bulk.clone_source")
        self.clone_src = self.entry("model@example.org", "bulk.clone_source", 260)
        form.addRow(src_label, self.pair(self.clone_src_profile, self.clone_src))
        dst_label, self.clone_dst_profile = self.profile_menu("bulk.clone_new")
        self.clone_new = self.entry("new@example.org", "bulk.clone_new", 260)
        form.addRow(dst_label, self.pair(self.clone_dst_profile, self.clone_new))
        self.clone_own: dict[str, QLineEdit] = {}
        for attr in ("displayName", "givenName", "sn"):
            label = QLabel(t(f"bulk.own.{attr}"))
            entry = self.entry("", f"bulk.own.{attr}", 260)
            label.setBuddy(entry)
            form.addRow(label, self.pair(entry))
            self.clone_own[attr] = entry
        box.addLayout(form)
        self.clone_lists = QCheckBox(t("bulk.clone_lists"))
        self.clone_lists.setChecked(True)
        self.clone_password = QCheckBox(t("bulk.clone_password"))
        self.clone_password.setChecked(True)
        self.clone_status = StatusLabel()
        box.addLayout(
            self.row(
                self.clone_lists,
                self.clone_password,
                self.button("bulk.plan", self.plan_clone),
            )
        )
        box.addWidget(self.clone_status)
        self.clone_panel = PlanPanel(self)
        self.clone_panel.after_apply = self.show_clone_password
        box.addWidget(self.clone_panel, 1)
        return tab

    def plan_clone(self) -> None:
        try:
            src_profile = self.by_name(self.clone_src_profile.currentText())
            dst_profile = self.by_name(self.clone_dst_profile.currentText())
        except ValueError as exc:
            self.clone_status.set("warning", str(exc))
            return
        source, new_name = self.clone_src.text().strip(), self.clone_new.text().strip()
        if not source or not new_name:
            self.clone_status.set("warning", t("bulk.need_source"))
            return
        own = {k: e.text().strip() for k, e in self.clone_own.items() if e.text().strip()}
        lists = self.clone_lists.isChecked()
        self._clone_password = (
            plans.generate_password() if self.clone_password.isChecked() else None
        )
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
            self.clone_panel.show_plans([(dst_profile, plan)], [])

        self.start_with(self.clone_status, [src_profile, dst_profile], work, done)

    def show_clone_password(self) -> None:
        if self._clone_password:
            from diamante.modules.accounts.qt import show_password

            password, self._clone_password = self._clone_password, None
            show_password(self, password)

    # -- CSV ---------------------------------------------------------------------
    def _build_csv(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        label, self.csv_profile = self.profile_menu("bulk.csv_profile")
        label.setHidden(self.csv_profile.isHidden())  # "Profile" alone, nothing to choose
        self.csv_status = StatusLabel()
        self.csv_status.set("info", t("bulk.csv_hint"))
        box.addLayout(
            self.row(
                label,
                self.csv_profile,
                self.button("bulk.csv_open", self.open_csv),
                self.button("bulk.csv_template", self.save_template),
            )
        )
        box.addWidget(self.csv_status)
        self.csv_panel = PlanPanel(self)
        box.addWidget(self.csv_panel, 1)
        return tab

    def open_csv(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, t("bulk.csv_open"), "", "CSV (*.csv);;* (*)")
        if chosen:
            self.preview_csv(Path(chosen))

    def preview_csv(self, path: Path) -> None:
        try:
            profile = self.by_name(self.csv_profile.currentText())
            rows = csvbulk.parse_csv(path.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError, UnicodeDecodeError) as exc:
            self.csv_status.set("danger", str(exc))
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
            self.csv_panel.show_plans(pending, errors)
            self.csv_status.set(
                "info",
                t("bulk.csv_summary", rows=len(result), changes=len(self.csv_panel.pending)),
            )

        self.start_with(self.csv_status, [profile], work, done)

    def save_template(self) -> None:
        chosen, _ = QFileDialog.getSaveFileName(self, t("bulk.csv_template"), "", "CSV (*.csv)")
        if not chosen:
            return
        try:
            Path(chosen).write_text(csvbulk.template(), encoding="utf-8")
        except OSError as exc:
            self.csv_status.set("danger", str(exc))
            return
        self.csv_status.set("ok", t("report.saved", path=chosen))
