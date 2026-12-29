"""Compare page (Qt). Read-only: it only reads the directory.

Up to four objects, each read from any saved profile; the result is a table with one
column per object, grouped by section. Every row carries a status in words and a
symbol, so differences never depend on colour alone.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile
from diamante.modules.audit_reports import default_output_folder
from diamante.modules.audit_reports.writers import write
from diamante.modules.compare import snapshots, words
from diamante.modules.compare.diff import SECTION_ATTRS, Comparison, digest_key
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
from diamante.qt import confirm, theme
from diamante.qt.page import ModulePage, make_tree

SLOTS = 4
SYMBOL = {"same": "=", "different": "≠", "missing": "±"}


def status_brushes() -> dict[str, QBrush]:
    palette = theme.current()
    return {
        "different": QBrush(QColor(palette.danger_text)),
        "missing": QBrush(QColor(palette.warning_text)),
    }


def render_comparison(
    tree: QTreeWidget,
    comparison: Comparison,
    *,
    only_diff: bool,
    needle: str,
    technical: bool = False,
) -> None:
    """Fill the table: attributes by their label and values in words, as on the cards
    (``technical``: names and values as the server keeps them). The technical name is
    always the tooltip of the first cell, and the filter looks in it too."""
    tree.clear()
    labels = comparison.labels()
    tree.setHeaderLabels([t("cmp.col.key"), *labels, t("cmp.col.status")])
    brushes = status_brushes()
    bold = QFont(tree.font())
    bold.setBold(True)
    kind = comparison.kind
    for section in comparison.sections:
        counts = section.counts()
        parent = QTreeWidgetItem(
            [
                t(
                    "cmp.section_summary",
                    title=t(section_title(section.id)),
                    different=counts["different"] + counts["missing"],
                    same=counts["same"],
                    hidden=section.hidden,
                )
            ]
        )
        parent.setFont(0, bold)
        tree.addTopLevelItem(parent)
        rows = section.rows
        if not technical:
            rows = sorted(rows, key=lambda r, s=section.id: words.sort_key(kind, s, r))
        for row in rows:
            if only_diff and not row.differs:
                continue
            key = words.key_text(kind, section.id, row.key, technical=technical)
            cells = words.cells(kind, section.id, row, technical=technical)
            if (
                needle
                and needle not in key.lower()
                and needle not in row.key.lower()
                and not any(needle in c.lower() for c in cells)
            ):
                continue
            values = [c.replace("\n", ", ") or "—" for c in cells]
            values.append(f"{SYMBOL[row.status]} {status_text(row.status)}")
            item = QTreeWidgetItem([key, *values])
            if section.id == SECTION_ATTRS:
                item.setToolTip(0, t("cmp.technical_tip", name=row.key))
            for c, value in enumerate(values[:-1], start=1):
                item.setToolTip(c, value)
            brush = brushes.get(row.status)
            if brush is not None:
                item.setForeground(len(values), brush)
            parent.addChild(item)
        parent.setExpanded(True)
    for c in range(tree.columnCount() - 1):  # the last one takes what is left
        tree.resizeColumnToContents(c)
        tree.setColumnWidth(c, min(tree.columnWidth(c), 420 if c == 0 else 300))


class ComparePage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "cmp.title")
        self.profiles: list[Profile] = list(app.store.all()) if hasattr(app, "store") else []
        if self.profile and all(p.id != self.profile.id for p in self.profiles):
            self.profiles.insert(0, self.profile)
        self.comparison: Comparison | None = None
        digest_key()  # keyring read on the GUI thread, before any worker needs it

        self.kind = QComboBox()
        for k in KINDS:
            self.kind.addItem(t(f"cmp.kind.{k}"), k)
        self.kind.setAccessibleName(t("cmp.kind").rstrip(":"))
        self.kind.currentIndexChanged.connect(lambda _i: self.on_kind())
        kind_label = QLabel(t("cmp.kind"))
        kind_label.setBuddy(self.kind)
        self.effective = QCheckBox(t("cmp.effective"))
        self.effective.setChecked(True)
        self.show_hidden = QCheckBox(t("cmp.show_hidden"))
        self.range_from = self._date_edit(date.today(), "cal.from")
        self.range_to = self._date_edit(date.today() + timedelta(days=31), "cal.to")
        self.range_folder = QLineEdit()
        self.range_folder.setPlaceholderText(t("cal.all_calendars"))
        self.range_folder.setAccessibleName(t("cal.all_calendars"))
        from_label = QLabel(t("cal.from"))
        from_label.setBuddy(self.range_from)
        to_label = QLabel(t("cal.to"))
        to_label.setBuddy(self.range_to)
        self.root.addLayout(self.row(kind_label, self.kind, self.effective, self.show_hidden))
        # the period of the events, on its own row, shown only for the events
        self.range_row = QWidget()
        range_layout = QHBoxLayout(self.range_row)
        range_layout.setContentsMargins(0, 0, 0, 0)
        self.range_folder.setMinimumWidth(220)
        for widget in (
            QLabel(t("cmp.range")),
            from_label,
            self.range_from,
            to_label,
            self.range_to,
            self.range_folder,
        ):
            range_layout.addWidget(widget)
        range_layout.addStretch(1)
        self.root.addWidget(self.range_row)

        grid = QGridLayout()
        names = [p.name for p in self.profiles]
        default = self.profile.name if self.profile else (names[0] if names else "")
        self.slot_profiles: list[QComboBox] = []
        self.slot_names: list[QLineEdit] = []
        for i in range(SLOTS):
            label = QLabel(t("cmp.object", n=i + 1))
            combo = QComboBox()
            combo.addItems(names)
            combo.setCurrentText(default)
            combo.setAccessibleName(t("cmp.object", n=i + 1) + " — " + t("qt.profile"))
            combo.setHidden(len(names) < 2)  # a choice only with more than one profile
            entry = QLineEdit()
            entry.setMinimumWidth(260)
            entry.setAccessibleName(t("cmp.object", n=i + 1))
            entry.returnPressed.connect(self.run)
            label.setBuddy(entry)
            pick = self.button("cmp.pick", lambda i=i: self.pick(i), busy=False)
            pick.setAccessibleName(t("cmp.pick_name", n=i + 1))
            pick.setToolTip(t("cmp.pick_tip"))
            r, c = i // 2, (i % 2) * 4
            grid.addWidget(label, r, c)
            grid.addWidget(combo, r, c + 1)
            grid.addWidget(entry, r, c + 2)
            grid.addWidget(pick, r, c + 3)
            self.slot_profiles.append(combo)
            self.slot_names.append(entry)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(6, 1)
        grid.setHorizontalSpacing(8)
        self.root.addLayout(grid)

        self.compare_btn = self.primary(self.button("cmp.run", self.run))
        self.export_btn = self.button("cmp.export", self.export, busy=False)
        self.export_btn.setEnabled(False)
        self.save_btn = self.button("snap.save", self.save_snapshots, busy=False)
        self.save_btn.setEnabled(False)
        self.since_btn = self.button("snap.compare", self.since_snapshot)
        self.only_diff = QCheckBox(t("cmp.only_differences"))
        self.only_diff.setChecked(True)
        self.only_diff.toggled.connect(lambda _c: self.render())
        self.technical = QCheckBox(t("cmp.technical"))
        self.technical.setToolTip(t("cmp.technical_hint"))
        self.technical.toggled.connect(lambda _c: self.render())
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(t("cmp.filter_hint"))
        self.filter.setMinimumWidth(180)
        self.filter.setAccessibleName(t("cmp.filter").rstrip(":"))
        self.filter.textChanged.connect(lambda _s: self.render())
        filter_label = QLabel(t("cmp.filter"))
        filter_label.setBuddy(self.filter)
        self.root.addLayout(
            self.row(self.compare_btn, self.export_btn, self.save_btn, self.since_btn)
        )
        # how the table is shown, on its own row so that no button is cut
        view = QHBoxLayout()
        view.addWidget(self.only_diff)
        view.addWidget(self.technical)
        view.addStretch(1)
        view.addWidget(filter_label)
        self.filter.setMaximumWidth(320)
        view.addWidget(self.filter, 1)
        self.root.addLayout(view)
        self.tree = make_tree([t("cmp.col.key")], multi=True, empty=t("empty.compare"))
        self.tree.setRootIsDecorated(True)
        self.tree.setAccessibleName(t("cmp.title"))
        self.root.addWidget(self.tree, 1)
        self.root.addWidget(self.status)
        self.on_kind()

    def _date_edit(self, value: date, key: str) -> QLineEdit:
        edit = QLineEdit(value.isoformat())
        edit.setPlaceholderText("YYYY-MM-DD")
        # wide enough for a whole date (it was cut to "-12-15")
        edit.setMinimumWidth(edit.fontMetrics().horizontalAdvance("0000-00-00") + 24)
        edit.setMaximumWidth(edit.minimumWidth() + 20)
        edit.setAccessibleName(t(key).rstrip(":"))
        return edit

    # -- inputs ------------------------------------------------------------------
    @property
    def kind_id(self) -> str:
        return str(self.kind.currentData())

    def on_kind(self) -> None:
        kind = self.kind_id
        self.effective.setEnabled(kind in ("account", "domain"))
        self.show_hidden.setEnabled(kind in ("account", "cos", "dl", "resource", "domain"))
        self.range_row.setHidden(kind not in DELEGATED_KINDS)
        placeholder = {"cos": "cos-name", "domain": "example.org"}.get(kind, "name@example.org")
        for entry in self.slot_names:
            entry.setPlaceholderText(placeholder)

    def pick(self, slot: int) -> None:
        """Choose the object of a slot by searching, instead of typing its whole name."""
        from diamante.qt.objects import pick_object

        kind = self.kind_id if self.kind_id in ("cos", "dl", "resource", "domain") else "account"
        name = pick_object(self.app, kind, t("cmp.pick_name", n=slot + 1))
        if name:
            self.slot_names[slot].setText(name)

    def compare_objects(self, kind: str, names: list[str]) -> None:
        """Called from an object's card or menu: put the objects side by side now."""
        index = self.kind.findData(kind)
        if index < 0 or self.busy:
            return
        self.kind.setCurrentIndex(index)
        for i, entry in enumerate(self.slot_names):
            entry.setText(names[i] if i < len(names) else "")
            if self.profile is not None:
                self.slot_profiles[i].setCurrentText(self.profile.name)
        if len(names) >= 2:
            self.run()
        else:
            self.slot_names[min(len(names), SLOTS - 1)].setFocus()

    def targets(self) -> list[Target]:
        by_name = {p.name: p for p in self.profiles}
        out = []
        for combo, entry in zip(self.slot_profiles, self.slot_names, strict=True):
            name = entry.text().strip()
            profile = by_name.get(combo.currentText())
            if name and profile is not None:
                out.append(Target(profile, name))
        return out

    def build_options(self) -> Options:
        options = Options(
            effective=self.effective.isChecked(), show_hidden=self.show_hidden.isChecked()
        )
        if self.kind_id not in DELEGATED_KINDS:
            return options
        start = datetime.fromisoformat(self.range_from.text().strip()).astimezone()
        end = datetime.fromisoformat(self.range_to.text().strip()).astimezone()
        folder = self.range_folder.text().strip() or None
        options = Options(start=start, end=end, folder=folder)
        options.event_range()  # validates the order
        return options

    # -- run ---------------------------------------------------------------------
    def run(self) -> None:
        if self.busy:
            return
        targets = self.targets()
        if len(targets) < 2:
            self.status.set("warning", t("cmp.need_two"))
            return
        # Passwords are read on the GUI thread (keyring backends may not be thread-safe).
        passwords: dict[str, str] = {}
        try:
            for target in targets:
                if target.profile.id not in passwords:
                    passwords[target.profile.id] = secrets.require_password(target.profile.id)
        except DiamanteError as exc:
            self.status.set("danger", str(exc))
            return
        kind = self.kind_id
        try:
            options = self.build_options()
        except ValueError:
            self.status.set("warning", t("cal.bad_range"))
            return
        if kind in DELEGATED_KINDS and not self.confirm_delegation(targets, options):
            return
        self.start(
            lambda: run_comparison(kind, targets, lambda p: passwords[p.id], options),
            self.done,
            text=t("cmp.running"),
            failed_key="cmp.failed",
        )

    def confirm_delegation(self, targets: list[Target], options: Options) -> bool:
        """Other people's calendars: write mode, then a confirmation (audited on open)."""
        change = events_access_change(targets, options)
        if not change.lines:
            return True
        for target in targets:
            if target.profile.use_admin and not target.profile.write_mode_enabled:
                self.status.set("warning", t("mbx.write_mode_needed", name=target.profile.name))
                return False
        return confirm.ask_confirmation(self, change, dry_run=False)

    def done(self, result: Comparison) -> None:
        self.comparison = result
        self.export_btn.setEnabled(True)
        self.save_btn.setEnabled(
            result.kind in snapshots.KINDS
            and not result.entities[0].source.startswith(t("snap.label"))
        )
        self.render()
        if hasattr(self.app, "remember") and result.kind in ("account", "dl", "cos"):
            for entity in result.entities:
                if not entity.source.startswith(t("snap.label")):
                    self.app.remember(result.kind, entity.name)

    # -- snapshots ---------------------------------------------------------------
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
            self.status.set("danger", t("cmp.failed", detail=str(exc)))
            return
        self.status.set("ok", t("snap.saved_count", count=len(saved)))

    def since_snapshot(self) -> None:
        """Object 1 now, next to its latest snapshot ("what changed since")."""
        if self.busy:
            return
        kind = self.kind_id
        targets = self.targets()
        if kind not in snapshots.KINDS or not targets:
            self.status.set("warning", t("snap.need_object"))
            return
        target = targets[0]
        try:
            path = snapshots.find(target.profile, kind, target.name)
            password = secrets.require_password(target.profile.id)
        except (snapshots.SnapshotError, DiamanteError) as exc:
            self.status.set("danger", str(exc))
            return
        options = Options(show_hidden=self.show_hidden.isChecked())
        label = t("snap.label")
        self.start(
            lambda: compare_with_snapshot(
                kind, target, path, lambda p: password, options, label=label
            ),
            self.done,
            text=t("cmp.running"),
            failed_key="cmp.failed",
        )

    # -- table -------------------------------------------------------------------
    def render(self) -> None:
        if self.comparison is None:
            self.tree.clear()
            return
        render_comparison(
            self.tree,
            self.comparison,
            only_diff=self.only_diff.isChecked(),
            needle=self.filter.text().strip().lower(),
            technical=self.technical.isChecked(),
        )
        self.status.set("info", t("cmp.total", count=self.comparison.differences))

    # -- export ------------------------------------------------------------------
    def export(self) -> None:
        if self.comparison is None or self.profile is None:
            return
        initial = default_output_folder(self.profile)
        chosen = QFileDialog.getExistingDirectory(self, t("cmp.export"), str(initial))
        if not chosen:
            return
        report = to_report(
            self.comparison,
            only_differences=self.only_diff.isChecked(),
            host=self.profile.host,
            profile_name=self.profile.name,
        )
        try:
            paths = write(report, Path(chosen))
        except OSError as exc:
            self.status.set("danger", t("cmp.failed", detail=str(exc)))
            return
        self.status.set("ok", "\n".join(t("report.saved", path=str(p)) for p in paths))
