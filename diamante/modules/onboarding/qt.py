"""Onboarding page (Qt): the profile's templates on the left; on the right a "New
employee" tab (the person's names and details, the address computed from the template)
and a "Template" tab to edit what a new employee gets. Templates are saved on this
computer; creating the employee is one plan, confirmed step by step, run or dry-run in
the background (write mode, audit log). The generated password is shown once."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from diamante.core import paths
from diamante.core.i18n import t
from diamante.modules.accounts.plans import generate_password
from diamante.modules.accounts.qt import show_password
from diamante.modules.onboarding import plans, templates
from diamante.modules.onboarding.templates import OnboardingTemplate, TemplateFileError
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    fit_columns,
    item_data,
    make_tree,
    set_tree_menu,
    tree_item,
)
from diamante.qt.plans import PlanRunner
from diamante.qt.widgets import ReadOnlyText, add_row, muted

KIND = "account"
FILE_FILTER = "JSON (*.json)"


def _lines(widget: QPlainTextEdit) -> list[str]:
    return [line.strip() for line in widget.toPlainText().splitlines() if line.strip()]


def parse_attrs(lines: list[str]) -> dict[str, str]:
    """``name=value`` per line."""
    out: dict[str, str] = {}
    for line in lines:
        name, sep, value = line.partition("=")
        if not sep or not name.strip():
            raise ValueError(t("onb.bad_attr_line", line=line))
        out[name.strip()] = value.strip()
    return out


def parse_shares(lines: list[str]) -> list[dict[str, str]]:
    """``mailbox [folder] [level]`` per line, e.g. ``office@example.org /Inbox edit``."""
    out = []
    for line in lines:
        parts = line.split()
        if not 1 <= len(parts) <= 3:
            raise ValueError(t("onb.bad_share_line", line=line))
        share = {"mailbox": parts[0]}
        for part in parts[1:]:
            share["level" if part in ("read", "edit", "manage") else "folder"] = part
        out.append(share)
    return out


def share_line(share: templates.ShareSpec) -> str:
    return f"{share.mailbox} {share.folder} {share.level}"


class OnboardingPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "onb.title")
        self.template: OnboardingTemplate | None = None
        self.editing: str | None = None  # name of the template in the editor

        intro = muted(t("onb.intro"))
        intro.setWordWrap(True)
        self.root.addWidget(intro)

        self.table = make_tree([t("onb.col.name"), t("onb.col.domain"), t("onb.col.description")])
        self.table.setAccessibleName(t("onb.templates"))
        self.table.itemSelectionChanged.connect(self._selected)
        set_tree_menu(self.table, self._table_menu)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(self.table, 1)
        lv.addLayout(
            self.row(
                self.button("onb.new_template", self.new_template, busy=False),
                self.button("onb.import", self.import_templates, busy=False),
                self.button("onb.export", self.export_templates, busy=False),
            )
        )

        self.tabs = QTabWidget()
        self.tabs.addTab(self._person_tab(), t("onb.tab.person"))
        self.tabs.addTab(self._scroll(self._template_tab()), t("onb.tab.template"))

        top = QSplitter(Qt.Orientation.Horizontal)
        top.addWidget(left)
        top.addWidget(self.tabs)
        top.setSizes([340, 660])
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(top)
        results_box = QGroupBox(t("qt.results"))
        rb = QVBoxLayout(results_box)
        self.results = ReadOnlyText(wrap=True)
        self.results.setAccessibleName(t("qt.results"))
        rb.addWidget(self.results)
        split.addWidget(results_box)
        split.setSizes([560, 120])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.status)
        self.runner = PlanRunner(self, self.results)
        self.refresh()

    # -- storage -----------------------------------------------------------------
    def store(self) -> templates.TemplateStore | None:
        if self.profile is None:
            return None
        return templates.TemplateStore(self.profile.id)

    def refresh(self, select: str | None = None) -> None:
        store = self.store()
        self.table.clear()
        if store is None:
            return
        try:
            found = store.all()
        except TemplateFileError as exc:
            self.status.set("danger", str(exc))
            return
        chosen = None
        for tpl in found:
            item = tree_item((tpl.name, "@" + tpl.domain, tpl.description), tpl.name)
            self.table.addTopLevelItem(item)
            if select and tpl.name.lower() == select.lower():
                chosen = item
        fit_columns(self.table)
        if chosen is None and self.table.topLevelItemCount():
            chosen = self.table.topLevelItem(0)
        if chosen is not None:
            self.table.setCurrentItem(chosen)
        else:
            self.show_template(None)

    def _selected(self) -> None:
        items = self.table.selectedItems()
        store = self.store()
        if len(items) != 1 or store is None:
            return
        try:
            self.show_template(store.get(str(item_data(items[0]))))
        except (KeyError, TemplateFileError) as exc:
            self.status.set("danger", str(exc))

    def _table_menu(self) -> list[MenuEntry]:
        if len(self.table.selectedItems()) != 1:
            return []
        return [
            (t("onb.use"), lambda: self.tabs.setCurrentIndex(0), False),
            (t("onb.edit"), lambda: self.tabs.setCurrentIndex(1), False),
            (t("onb.duplicate"), self.duplicate, False),
            (t("onb.delete_template"), self.delete_template, True),
        ]

    # -- new employee tab ----------------------------------------------------------
    def _person_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)
        self.chosen = QLabel(t("onb.no_template"))
        self.chosen.setWordWrap(True)
        add_row(form, t("onb.template"), self.chosen)
        self.given = QLineEdit()
        self.surname = QLineEdit()
        self.display = QLineEdit()
        self.address = QLineEdit()
        for entry in (self.given, self.surname):
            entry.textChanged.connect(self.update_preview)
        add_row(form, t("onb.f.given"), self.given)
        add_row(form, t("onb.f.surname"), self.surname)
        add_row(form, t("onb.f.display"), self.display)
        add_row(form, t("onb.f.address"), self.address)
        self.aliases = QLabel("")
        self.aliases.setWordWrap(True)
        add_row(form, t("onb.f.aliases"), self.aliases)
        self.person_attrs: dict[str, QLineEdit] = {}
        for key in plans.PERSON_ATTRS:
            entry = QLineEdit()
            add_row(form, t(f"onb.f.{key}"), entry)
            self.person_attrs[key] = entry
        note = muted(t("onb.person_note"))
        note.setWordWrap(True)
        form.addRow(note)
        actions = self.row(self.button("onb.build", self.onboard), self.make_dry_run())
        hint = self.read_only_hint("queue.read_only_hint")
        if hint is not None:
            actions.addWidget(hint)
        form.addRow(actions)
        return widget

    def update_preview(self) -> None:
        tpl = self.template
        given, surname = self.given.text(), self.surname.text()
        self.display.setPlaceholderText(f"{given.strip()} {surname.strip()}".strip())
        if tpl is None:
            self.address.setPlaceholderText("")
            self.aliases.setText("")
            return
        try:
            self.address.setPlaceholderText(tpl.address(given, surname))
            self.aliases.setText(", ".join(tpl.aliases(given, surname)) or t("onb.none"))
        except ValueError:
            self.address.setPlaceholderText(f"{tpl.address_pattern}@{tpl.domain}")
            self.aliases.setText(", ".join(tpl.alias_patterns) or t("onb.none"))

    def person(self) -> plans.Person:
        return plans.Person(
            self.given.text(),
            self.surname.text(),
            self.display.text(),
            self.address.text(),
            {k: e.text() for k, e in self.person_attrs.items()},
        )

    def onboard(self) -> None:
        tpl = self.template
        if tpl is None:
            self.status.set("warning", t("onb.no_template"))
            return
        person = self.person()
        try:
            plans.account_attrs(tpl, person)
            plans.new_address(tpl, person)
        except ValueError as exc:
            self.status.set("warning", str(exc))
            return
        password = generate_password()
        self.runner.build(
            lambda c: plans.plan_onboard(c, tpl, person, password=password),
            after=self.clear_person,
            after_first=lambda: show_password(self, password),
            reload=self._remember,
        )

    def _remember(self, address: str) -> None:
        if hasattr(self.app, "remember"):
            self.app.remember(KIND, address)

    def clear_person(self) -> None:
        for entry in (self.given, self.surname, self.display, self.address):
            entry.clear()
        for entry in self.person_attrs.values():
            entry.clear()

    # -- template tab ------------------------------------------------------------
    @staticmethod
    def _scroll(widget: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(widget)
        return area

    def _text(self, rows: int = 3) -> QPlainTextEdit:
        box = QPlainTextEdit()
        box.setTabChangesFocus(True)
        box.setFixedHeight(box.fontMetrics().lineSpacing() * rows + 16)
        return box

    def _template_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)
        self.t_name = QLineEdit()
        self.t_description = QLineEdit()
        self.t_domain = QLineEdit()
        self.t_domain.setPlaceholderText("example.org")
        self.t_pattern = QLineEdit()
        self.t_pattern.setPlaceholderText("{given}.{surname}")
        self.t_aliases = self._text(2)
        self.t_aliases.setPlaceholderText("{g}.{surname}")
        self.t_cos = QLineEdit()
        self.t_cos.setPlaceholderText("default")
        self.t_lists = self._text()
        self.t_lists.setPlaceholderText("staff@example.org")
        self.t_attrs = self._text()
        self.t_attrs.setPlaceholderText("company=Example\nl=Rome")
        self.t_must_change = QCheckBox(t("onb.f.must_change"))
        self.t_shares = self._text()
        self.t_shares.setPlaceholderText("office@example.org /Inbox edit")
        for label, entry in (
            ("onb.f.name", self.t_name),
            ("onb.f.description", self.t_description),
            ("onb.f.domain", self.t_domain),
            ("onb.f.pattern", self.t_pattern),
            ("onb.f.alias_patterns", self.t_aliases),
            ("onb.f.cos", self.t_cos),
            ("onb.f.lists", self.t_lists),
            ("onb.f.attrs", self.t_attrs),
            ("onb.f.shares", self.t_shares),
        ):
            add_row(form, t(label), entry)
        hint = muted(t("onb.f.format_hint"))
        hint.setWordWrap(True)
        form.addRow("", hint)
        self.t_must_change.setAccessibleName(t("onb.f.must_change"))
        form.addRow("", self.t_must_change)
        sig = QGroupBox(t("onb.signature"))
        sig.setCheckable(True)
        sig.setChecked(False)
        sform = QFormLayout(sig)
        self.t_sig_box = sig
        self.t_sig_name = QLineEdit()
        self.t_sig_name.setPlaceholderText(t("onb.sig_default_name"))
        self.t_sig_html = self._text(4)
        self.t_sig_html.setPlaceholderText("<p><b>{{displayName}}</b><br>{{title}}</p>")
        self.t_sig_text = self._text(3)
        self.t_sig_default = QCheckBox(t("onb.f.sig_default"))
        add_row(sform, t("onb.f.sig_name"), self.t_sig_name)
        add_row(sform, "HTML", self.t_sig_html)
        add_row(sform, t("onb.f.sig_text"), self.t_sig_text)
        self.t_sig_default.setAccessibleName(t("onb.f.sig_default"))
        sform.addRow("", self.t_sig_default)
        form.addRow(sig)
        note = muted(t("onb.template_note"))
        note.setWordWrap(True)
        form.addRow(note)
        form.addRow(
            "",
            self.row(
                self.button("onb.save_template", self.save_template, busy=False),
                self.danger(self.button("onb.delete_template", self.delete_template, busy=False)),
            ),
        )
        return widget

    def show_template(self, tpl: OnboardingTemplate | None) -> None:
        self.template = tpl
        self.editing = tpl.name if tpl else None
        if tpl is None:
            self.chosen.setText(t("onb.no_template"))
            tpl = OnboardingTemplate(name="-", domain="example.org")
            self.t_name.clear()
            self.t_domain.clear()
        else:
            self.chosen.setText(self.summary(tpl))
            self.t_name.setText(tpl.name)
            self.t_domain.setText(tpl.domain)
        self.t_description.setText(tpl.description)
        self.t_pattern.setText(tpl.address_pattern)
        self.t_aliases.setPlainText("\n".join(tpl.alias_patterns))
        self.t_cos.setText(tpl.cos)
        self.t_lists.setPlainText("\n".join(tpl.lists))
        self.t_attrs.setPlainText("\n".join(f"{k}={v}" for k, v in tpl.attrs.items()))
        self.t_shares.setPlainText("\n".join(share_line(s) for s in tpl.shares))
        self.t_must_change.setChecked(tpl.must_change_password)
        sig = tpl.signature
        self.t_sig_box.setChecked(sig is not None)
        self.t_sig_name.setText(sig.name if sig else "")
        self.t_sig_html.setPlainText((sig.html or "") if sig else "")
        self.t_sig_text.setPlainText((sig.text or "") if sig else "")
        self.t_sig_default.setChecked(sig.set_default if sig else True)
        self.update_preview()

    @staticmethod
    def summary(tpl: OnboardingTemplate) -> str:
        parts = [f"{tpl.name} — {tpl.address_pattern}@{tpl.domain}"]
        if tpl.cos:
            parts.append(t("onb.sum.cos", name=tpl.cos))
        if tpl.lists:
            parts.append(t("onb.sum.lists", count=len(tpl.lists)))
        if tpl.attrs:
            parts.append(t("onb.sum.attrs", count=len(tpl.attrs)))
        if tpl.signature:
            parts.append(t("onb.sum.signature", name=tpl.signature.name))
        if tpl.shares:
            parts.append(t("onb.sum.shares", count=len(tpl.shares)))
        return " · ".join(parts)

    def edited(self) -> OnboardingTemplate:
        """The template in the editor (raises ValueError / TemplateFileError)."""
        data: dict[str, Any] = {
            "name": self.t_name.text(),
            "description": self.t_description.text(),
            "domain": self.t_domain.text(),
            "address_pattern": self.t_pattern.text() or "{given}.{surname}",
            "alias_patterns": _lines(self.t_aliases),
            "cos": self.t_cos.text().strip(),
            "lists": _lines(self.t_lists),
            "attrs": parse_attrs(_lines(self.t_attrs)),
            "must_change_password": self.t_must_change.isChecked(),
            "shares": parse_shares(_lines(self.t_shares)),
        }
        if self.t_sig_box.isChecked():
            data["signature"] = {
                "name": self.t_sig_name.text().strip() or t("onb.sig_default_name"),
                "html": self.t_sig_html.toPlainText() or None,
                "text": self.t_sig_text.toPlainText() or None,
                "set_default": self.t_sig_default.isChecked(),
            }
        return templates.parse(data)

    def save_template(self) -> None:
        store = self.store()
        if store is None:
            return
        try:
            tpl = self.edited()
            store.save(tpl, replace=self.editing)
        except (ValueError, OSError) as exc:
            self.status.set("warning", str(exc))
            return
        self.refresh(select=tpl.name)
        self.status.set("ok", t("onb.saved", name=tpl.name))

    def new_template(self) -> None:
        self.table.clearSelection()
        self.show_template(None)
        self.t_pattern.setText("{given}.{surname}")
        self.tabs.setCurrentIndex(1)
        self.t_name.setFocus()

    def duplicate(self) -> None:
        if self.template is None:
            return
        tpl = self.template
        self.show_template(tpl)
        self.editing = None
        self.template = None
        self.t_name.setText(t("onb.copy_of", name=tpl.name))
        self.tabs.setCurrentIndex(1)
        self.t_name.setFocus()

    def delete_template(self) -> None:
        store = self.store()
        name = self.editing
        if store is None or not name:
            return
        answer = QMessageBox.question(
            self, t("onb.delete_template"), t("onb.confirm_remove", name=name)
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            store.remove(name)
        except (OSError, TemplateFileError) as exc:
            self.status.set("danger", str(exc))
            return
        self.refresh()
        self.status.set("ok", t("onb.removed", name=name))

    # -- import / export -----------------------------------------------------------
    def import_templates(self) -> None:
        store = self.store()
        if store is None:
            return
        chosen, _ = QFileDialog.getOpenFileName(
            self, t("onb.import"), str(paths.exports_dir()), FILE_FILTER
        )
        if chosen:
            self.import_from(store, Path(chosen))

    def import_from(self, store: templates.TemplateStore, path: Path) -> None:
        try:
            names = store.import_file(path)
        except (TemplateFileError, OSError) as exc:
            self.status.set("danger", str(exc))
            return
        self.refresh(select=names[0] if names else None)
        self.status.set("ok", t("onb.imported", count=len(names), names=", ".join(names)))

    def export_templates(self) -> None:
        store = self.store()
        if store is None:
            return
        suggested = paths.exports_dir() / "Diamante onboarding templates.json"
        chosen, _ = QFileDialog.getSaveFileName(self, t("onb.export"), str(suggested), FILE_FILTER)
        if chosen:
            self.export_to(store, Path(chosen))

    def export_to(self, store: templates.TemplateStore, path: Path) -> None:
        if path.suffix.lower() != ".json":
            path = path.with_name(path.name + ".json")
        try:
            count = store.export(path)
        except (TemplateFileError, OSError) as exc:
            self.status.set("danger", str(exc))
            return
        self.status.set("ok", t("onb.exported", count=count, file=str(path)))

    # -- palette -------------------------------------------------------------------
    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("onb.quick_new"), self.focus_person), (t("onb.new_template"), self.new_template)]

    def focus_person(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.given.setFocus()
