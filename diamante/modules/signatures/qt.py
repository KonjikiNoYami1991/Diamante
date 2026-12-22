"""Signatures page (Qt).

Three steps, left to right on the action bar: 1. Preview is read-only (directory
attributes only). 2. "Check mailboxes" opens delegated sessions (write mode +
confirmation, audited per account) and shows per-account decisions and diffs.
3. "Apply" confirms every change and pushes it (or dry-runs it).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.modules.signatures import plans
from diamante.modules.signatures.template import PLACEHOLDERS, Template, TemplateError
from diamante.qt import confirm
from diamante.qt.outline import Line, OutlineView
from diamante.qt.page import ModulePage, fit_columns, make_tree, tree_item
from diamante.qt.widgets import ReadOnlyText, muted


def split_targets(raw: str) -> list[str]:
    return [x for x in raw.replace(",", " ").replace(";", " ").split() if x]


class SignaturesPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "sig.title")
        self.targets: list[plans.Target] = []
        self.decisions: list[plans.Decision] = []
        self.template: Template | None = None

        self.name = QLineEdit(t("sig.default_name"))
        self.name.setAccessibleName(t("sig.name").rstrip(":"))
        self.accounts = QLineEdit()
        self.accounts.setPlaceholderText("a@example.org b@example.org")
        self.accounts.setAccessibleName(t("sig.accounts").rstrip(":"))
        self.accounts.setMinimumWidth(300)
        self.domain = QLineEdit()
        self.domain.setPlaceholderText("example.org")
        self.domain.setAccessibleName(t("sig.domain").rstrip(":"))
        widgets: list[QWidget] = []
        for key, field in (
            ("sig.name", self.name),
            ("sig.accounts", self.accounts),
            ("sig.domain", self.domain),
        ):
            label = QLabel(t(key))
            label.setBuddy(field)
            widgets += [label, field]
        self.root.addLayout(self.row(*widgets))

        split = QSplitter(Qt.Orientation.Vertical)
        editors = QWidget()
        eb = QVBoxLayout(editors)
        eb.setContentsMargins(0, 0, 0, 0)
        eb.addWidget(
            muted(t("sig.placeholders", names=" ".join("{{" + p + "}}" for p in PLACEHOLDERS)))
        )
        self.editor_tabs = QTabWidget()
        self.boxes: dict[str, QPlainTextEdit] = {}
        for kind in ("html", "text"):
            tab = QWidget()
            tb = QVBoxLayout(tab)
            box = QPlainTextEdit()
            box.setTabChangesFocus(True)
            box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            box.setAccessibleName(t(f"sig.{kind}_template"))
            tb.addWidget(box, 1)
            tb.addLayout(
                self.row(self.button("sig.load_file", lambda k=kind: self.load_file(k), busy=False))
            )
            self.boxes[kind] = box
            self.editor_tabs.addTab(tab, t(f"sig.{kind}_template"))
        eb.addWidget(self.editor_tabs, 1)
        split.addWidget(editors)

        steps = QGroupBox(t("sig.steps"))
        sb = QVBoxLayout(steps)
        self.overwrite = QCheckBox(t("sig.overwrite"))
        self.set_default = QCheckBox(t("sig.set_default"))
        self.preview_btn = self.primary(self.button("sig.preview", self.preview))
        self.save_btn = self.button("sig.save_preview", self.save)
        self.check_btn = self.button("sig.check", self.check)
        self.apply_btn = self.danger(self.button("sig.apply", self.apply))
        sb.addLayout(
            self.row(
                self.preview_btn,
                self.save_btn,
                self.check_btn,
                self.apply_btn,
            )
        )
        sb.addLayout(self.row(self.overwrite, self.set_default))
        self.result_tabs = QTabWidget()
        self.accounts_tree = make_tree(
            [t("sig.col.account"), t("sig.col.state"), t("sig.col.detail")], multi=True
        )
        self.result_tabs.addTab(self.accounts_tree, t("sig.tab.accounts"))
        self.results = OutlineView()
        self.results.setPlaceholderText(t("sig.hint"))
        self.results.setAccessibleName(t("sig.tab.details"))
        self.result_tabs.addTab(self.results, t("sig.tab.details"))
        # the signature as it will look: a document, so plain text here
        self.preview_text = ReadOnlyText(wrap=True)
        self.preview_text.setPlaceholderText(t("sig.hint"))
        self.preview_text.setAccessibleName(t("sig.tab.preview"))
        self.result_tabs.addTab(self.preview_text, t("sig.tab.preview"))
        sb.addWidget(self.result_tabs, 1)
        split.addWidget(steps)
        split.setSizes([300, 320])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.write_bar("sig.read_only_hint"))
        self.root.addWidget(self.status)
        self.status.set("info", t("sig.hint"))
        self.update_buttons()

    # -- helpers -----------------------------------------------------------------
    def update_buttons(self) -> None:
        idle = not self.busy
        self.preview_btn.setEnabled(idle)
        self.save_btn.setEnabled(idle and bool(self.targets))
        self.check_btn.setEnabled(idle and self.writable and bool(self.targets))
        self.apply_btn.setEnabled(
            idle
            and self.writable
            and any(d.action in (plans.CREATE, plans.UPDATE) for d in self.decisions)
        )

    def set_busy(self, busy: bool, text: str = "") -> None:
        super().set_busy(busy, text)
        self.update_buttons()

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.signatures"), self.focus_editor)]

    def focus_editor(self) -> None:
        self.editor_tabs.setCurrentIndex(0)
        self.boxes["html"].setFocus()

    def current_template(self) -> Template | None:
        bodies = {k: b.toPlainText() for k, b in self.boxes.items()}
        try:
            return Template(
                name=self.name.text().strip(),
                html=bodies["html"] if bodies["html"].strip() else None,
                text=bodies["text"] if bodies["text"].strip() else None,
            )
        except TemplateError as exc:
            self.status.set("warning", str(exc))
            return None

    def load_file(self, kind: str) -> None:
        pattern = "HTML (*.html *.htm);;* (*)" if kind == "html" else "Text (*.txt);;* (*)"
        path, _ = QFileDialog.getOpenFileName(self, t("sig.load_file"), "", pattern)
        if path:
            self.load_path(kind, Path(path))

    def load_path(self, kind: str, path: Path) -> None:
        try:
            self.boxes[kind].setPlainText(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as exc:
            self.status.set("danger", str(exc))

    def _show_accounts(self, rows: list[tuple[str, str, str]]) -> None:
        self.accounts_tree.clear()
        for row in rows:
            self.accounts_tree.addTopLevelItem(tree_item(row, row[0]))
        fit_columns(self.accounts_tree)
        self.result_tabs.setCurrentIndex(0)

    # -- 1. preview (read-only) --------------------------------------------------
    def preview(self) -> None:
        if self.busy or self.profile is None:
            return
        template = self.current_template()
        if template is None:
            return
        accounts, domain = split_targets(self.accounts.text()), self.domain.text().strip() or None
        if not accounts and not domain:
            self.status.set("warning", t("sig.need_targets"))
            return
        self.decisions = []

        def work() -> list[plans.Target]:
            try:
                return plans.preview(self.client(), template, accounts=accounts, domain=domain)
            except Exception:
                self.drop_client()
                raise

        def done(result: list[plans.Target]) -> None:
            self.template, self.targets = template, result
            rows = []
            for x in result:
                if x.rendered is None:
                    rows.append((x.account, "error", x.error or ""))
                else:
                    missing = ", ".join(x.rendered.missing) or "-"
                    rows.append((x.account, t("sig.ready"), f"{t('sig.missing')}: {missing}"))
            self._show_accounts(rows)
            lines: list[Line] = [t("sig.previewed", count=len(result))]
            lines += [
                (f"  {x.account}: {x.error}", "danger")
                if x.rendered is None
                else f"  {x.account}: {t('sig.ready')}"
                for x in result
            ]
            self.results.set_lines(lines)
            body: list[str] = []
            first = next((x for x in result if x.rendered), None)
            if first and first.rendered:
                for ctype, text in first.rendered.contents().items():
                    body += [f"--- {first.account} ({ctype}) ---", text, ""]
            self.preview_text.set_lines(body)
            self.status.set("ok", t("sig.previewed", count=len(result)))
            self.update_buttons()

        self.start(work, done, text=t("queue.loading"), failed_key="queue.error")

    def save(self) -> None:
        if not self.targets:
            return
        folder = QFileDialog.getExistingDirectory(self, t("sig.save_preview"))
        if folder:
            self.save_to(Path(folder))

    def save_to(self, folder: Path) -> None:
        try:
            written = plans.save_preview(self.targets, folder)
        except OSError as exc:
            self.status.set("danger", str(exc))
            return
        self.status.set("ok", t("sig.saved", count=len(written), folder=str(folder)))

    # -- 2. check mailboxes (delegated reads) --------------------------------------
    def check(self) -> None:
        if self.busy or not self.writable or not self.targets or self.template is None:
            return
        if not confirm.ask_confirmation(self, plans.delegation_change(self.targets), dry_run=False):
            return
        template, targets, profile = self.template, self.targets, self.profile
        overwrite, set_default = self.overwrite.isChecked(), self.set_default.isChecked()

        def work() -> list[plans.Decision]:
            try:
                return plans.analyse(
                    self.client(),
                    profile,
                    template,
                    targets,
                    overwrite=overwrite,
                    set_default=set_default,
                )
            except Exception:
                self.drop_client()
                raise

        def done(result: list[plans.Decision]) -> None:
            self.decisions = result
            self._show_accounts(
                [(d.account, plans.action_text(d.action), d.message or "") for d in result]
            )
            lines: list[Line] = []
            for d in result:
                lines.append(
                    f"{d.account}: {plans.action_text(d.action)}"
                    + (f" - {d.message}" if d.message else "")
                )
                lines += [f"    {line}" for line in d.diff_lines()]
            todo = plans.changes(template, result)
            lines += ["", (t("sig.to_change", count=len(todo)), "info")]
            self.results.set_lines(lines)
            self.status.set("info", t("sig.to_change", count=len(todo)))
            self.update_buttons()

        self.start(work, done, text=t("sig.checking"), failed_key="queue.error")

    # -- 3. apply ----------------------------------------------------------------
    def apply(self) -> None:
        if self.busy or not self.writable or self.template is None:
            return
        template, decisions = self.template, self.decisions
        todo = plans.changes(template, decisions)
        if not todo:
            self.status.set("info", t("account.nothing_to_do"))
            return
        profile = self.profile

        def work(dry_run: bool) -> list[tuple[str, str]]:
            client = None if dry_run else self.client()
            return plans.push(client, profile, template, decisions, dry_run=dry_run)

        def done(result: list[tuple[str, str]], dry_run: bool) -> None:
            failed = [r for r in result if r[1] not in ("ok", "dry-run")]
            shown = [(account, plans.push_result_text(res), "") for account, res in result]
            self._show_accounts(shown)
            self.results.set_lines(
                [
                    (f"{account}: {text}", "ok" if res in ("ok", "dry-run") else "danger")
                    for (account, res), (_a, text, _x) in zip(result, shown, strict=True)
                ]
            )
            if not dry_run:
                self.decisions = []  # the mailboxes changed: check again before re-applying
            if failed:
                self.status.set("danger", t("sig.some_failed", count=len(failed)))
            else:
                self.status.set("ok", t("account.done"))
            self.update_buttons()

        self.confirm_and_run(plans.campaign_change(template, todo), work, done)
