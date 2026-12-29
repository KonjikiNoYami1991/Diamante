"""Distribution lists page (Qt): a list card with Members, Aliases, Properties, Owners and
General tabs. Loading is read-only. Every change (create, delete, members, aliases,
properties) is a plan built from the list's current state, confirmed step by step and run
or dry-run in the background (write mode, audit log)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules.accounts.api import validate_email
from diamante.modules.accounts.plans import Plan
from diamante.modules.accounts.qt import _buttons
from diamante.modules.lists import MODULE_ID, api, plans
from diamante.modules.lists.api import DistList
from diamante.qt.browser import ObjectBrowser
from diamante.qt.card import AttributeTable, CardStart, ObjectCard
from diamante.qt.dialogs import Dialog, ask_line
from diamante.qt.objects import DuplicateDialog, ask_duplicate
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
from diamante.qt.widgets import StatusLabel, add_row, muted

KIND = "dl"
# Booleans: (attribute, value when the attribute is not set) - see the attribute reference.
BOOL_DEFAULTS = {
    "zimbraPrefReplyToEnabled": False,
    "zimbraDistributionListSendShareMessageToNewMembers": True,  # "if not set, ... send"
}


def badges(dl: DistList) -> list[tuple[str, str]]:
    out = [("info", t("dl.badge.dynamic"))] if dl.dynamic else []
    if dl.get("zimbraMailStatus") == "disabled":
        out.append(("danger", t("dl.badge.disabled")))
    if dl.get("zimbraHideInGal") == "TRUE":
        out.append(("warning", t("account.badge.hidden")))
    if not dl.owners:
        out.append(("info", t("dl.badge.no_owner")))
    return out


class ListsPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "dl.title")
        self.dl: DistList | None = None

        # the address of the open list: typed in the list's box, never shown here
        self.name = QLineEdit(self)
        self.name.setAccessibleName(t("dl.list"))
        self.name.hide()
        self.reload_btn = self.button("account.reload", lambda: self.reload())
        self.header.addWidget(self.primary(self.button("dl.new", self.new_list)))

        self.start_panel = CardStart(
            t("dl.press_load"), lambda name: self.load(name), app=app, kind=KIND
        )
        self.card = ObjectCard(t("dl.press_load"), on_close=self.close_card, start=self.start_panel)
        if hasattr(app, "register_duplicator"):
            app.register_duplicator(KIND, MODULE_ID, self.duplicate)
        self.card.add_object_actions(app, KIND, lambda: self.dl.name if self.dl else "")
        self.card.add_action(self.button("dl.rename", self.rename))
        self.rule_btn = self.button("dl.rule", self.change_rule)
        self.rule_btn.setVisible(False)
        self.card.add_action(self.rule_btn)
        self.card.add_action(self.danger(self.button("dl.delete", self.delete)))
        self.card.end_actions()
        self.card.add_header_button(self.reload_btn)
        self.card.add_tab(self._members_tab(), t("dl.tab.members"))
        self.card.add_tab(self._aliases_tab(), t("account.aliases"))
        self.card.add_tab(self._properties_tab(), t("dl.tab.properties"))
        self.card.add_tab(self._owners_tab(), t("dl.tab.owners"))
        self.general = AttributeTable()
        self.card.add_tab(self.general, t("account.tab.general"))

        self.browser = ObjectBrowser(self, "dl", lambda name: self.load(name))
        side = QSplitter(Qt.Orientation.Horizontal)
        side.addWidget(self.browser)
        side.addWidget(self.card)
        side.setSizes([310, 900])
        side.setChildrenCollapsible(False)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(side)
        self.results_group, self.results = self.results_box()
        split.addWidget(self.results_group)
        split.setSizes([540, 130])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.write_bar("queue.read_only_hint"))
        self.root.addWidget(self.status)
        self.runner = PlanRunner(self, self.results)
        self.reload_btn.setEnabled(False)
        if hasattr(app, "register_opener"):
            app.register_opener(KIND, MODULE_ID, self.load)

    # -- tabs --------------------------------------------------------------------
    def _members_tab(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        self.member_filter = QLineEdit()
        self.member_filter.setPlaceholderText(t("dl.filter_members"))
        self.member_filter.setAccessibleName(t("dl.filter_members"))
        self.member_filter.setClearButtonEnabled(True)
        self.member_filter.textChanged.connect(lambda _s: self.filter_members())
        box.addWidget(self.member_filter)
        self.member_tree = make_tree([t("dl.col.member")], multi=True)
        self.member_tree.setAccessibleName(t("dl.tab.members"))
        set_tree_menu(self.member_tree, self._member_menu)
        box.addWidget(self.member_tree, 1)
        self.paste = QPlainTextEdit()
        self.paste.setTabChangesFocus(True)
        self.paste.setPlaceholderText(t("dl.paste_hint"))
        self.paste.setAccessibleName(t("dl.paste_label"))
        self.paste.setMaximumHeight(80)
        paste_label = QLabel(t("dl.paste_label"))
        paste_label.setBuddy(self.paste)
        box.addWidget(paste_label)
        box.addWidget(self.paste)
        self.add_members_btn = self.button("dl.members_add", lambda: self.members(add=True))
        self.remove_members_btn = self.button("dl.members_remove", lambda: self.members(add=False))
        self.dynamic_note = muted(t("dl.dynamic_note"))
        self.dynamic_note.setVisible(False)
        box.addLayout(self.row(self.add_members_btn, self.remove_members_btn, self.dynamic_note))
        return tab

    def _aliases_tab(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        self.alias_tree = make_tree([t("account.aliases")], multi=True)
        set_tree_menu(
            self.alias_tree,
            lambda: (
                [(t("account.alias_remove"), self.remove_selected_aliases, True)]
                if self.alias_tree.selectedItems()
                else []
            ),
        )
        box.addWidget(self.alias_tree, 1)
        self.alias = QLineEdit()
        self.alias.setPlaceholderText(t("account.alias_hint"))
        self.alias.setAccessibleName(t("account.aliases"))
        self.alias.returnPressed.connect(lambda: self.aliases(add=True))
        box.addLayout(
            self.row(
                self.alias,
                self.button("account.alias_add", lambda: self.aliases(add=True)),
                self.button("account.alias_remove", lambda: self.aliases(add=False)),
                stretch=False,
            )
        )
        return tab

    def _properties_tab(self) -> QWidget:
        tab = QWidget()
        form = QFormLayout(tab)
        self.props: dict[str, QLineEdit | QPlainTextEdit | QCheckBox] = {}
        for name, kind in api.PROPERTY_ATTRS:
            label = t(f"dl.prop.{name}")
            if kind == "bool":
                widget: QLineEdit | QPlainTextEdit | QCheckBox = QCheckBox(label)
                widget.setAccessibleName(label)
                form.addRow("", widget)
            elif name == "zimbraNotes":
                widget = QPlainTextEdit()
                widget.setTabChangesFocus(True)
                widget.setMaximumHeight(70)
                add_row(form, label, widget)
            else:
                widget = QLineEdit()
                add_row(form, label, widget)
            self.props[name] = widget
        self.props["zimbraPrefReplyToAddress"].setPlaceholderText("reply@example.org")  # type: ignore[union-attr]
        form.addRow(muted(t("dl.props_note")))
        form.addRow(
            "", self.row(self.primary(self.button("dl.save_properties", self.save_properties)))
        )
        return tab

    def _owners_tab(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        self.owner_tree = make_tree([t("dl.col.owner"), t("dl.col.type")], multi=True)
        self.owner_tree.setAccessibleName(t("dl.tab.owners"))
        set_tree_menu(self.owner_tree, self._owner_menu)
        box.addWidget(self.owner_tree, 1)
        note = muted(t("dl.owners_note"))
        note.setWordWrap(True)
        box.addWidget(note)
        return tab

    # -- menus -------------------------------------------------------------------
    def _open_entries(self, name: str) -> list[MenuEntry]:
        openers = getattr(self.app, "openers", {})
        entries: list[MenuEntry] = []
        if "account" in openers:
            entries.append(
                (t("qt.open_account"), lambda: self.app.open_object("account", name), False)
            )
        entries.append((t("dl.open_as_list"), lambda: self.load(name), False))
        return entries

    def _member_menu(self) -> list[MenuEntry]:
        selected = [str(item_data(i)) for i in self.member_tree.selectedItems()]
        if not selected:
            return []
        entries = self._open_entries(selected[0]) if len(selected) == 1 else []
        if self.dl is not None and not self.dl.dynamic:
            entries.append((t("dl.remove_selected"), self.remove_selected_members, True))
        return entries

    def _owner_menu(self) -> list[MenuEntry]:
        items = self.owner_tree.selectedItems()
        if len(items) != 1:
            return []
        return self._open_entries(str(item_data(items[0])))

    # -- load --------------------------------------------------------------------
    def load(self, name: str | None = None) -> None:
        name = (name or self.name.text()).strip()
        if self.busy or self.profile is None or not name:
            return
        self.name.setText(name)

        def work() -> DistList:
            try:
                return api.get_list(self.client(), name)
            except ValueError:
                raise
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.loaded, text=t("queue.loading"), failed_key="queue.error")

    def reload(self) -> None:
        if self.dl is not None:
            self.load(self.dl.name)

    def loaded(self, dl: DistList) -> None:
        self.dl = dl
        self.browser.select(dl.name)
        sub = [dl.get("displayName") or "", t("dl.members_count", count=len(dl.members))]
        self.card.set_header(dl.name, " · ".join(x for x in sub if x), badges(dl))
        self.member_tree.clear()
        for m in dl.members:
            self.member_tree.addTopLevelItem(tree_item((m,), m))
        self.filter_members()
        self.alias_tree.clear()
        for alias in dl.aliases:
            self.alias_tree.addTopLevelItem(tree_item((alias,), alias))
        self.owner_tree.clear()
        for o in dl.owners:
            self.owner_tree.addTopLevelItem(tree_item((o.name, o.type), o.name))
        fit_columns(self.owner_tree)
        self._fill_properties(dl)
        rows = [
            ("ID", dl.id),
            (t("dl.badge.dynamic"), t("report.yes" if dl.dynamic else "report.no")),
        ]
        rows += [(k, ", ".join(v)) for k, v in sorted(dl.attrs.items())]
        self.general.set_rows(rows)
        editable = not dl.dynamic
        for widget in (self.paste, self.add_members_btn, self.remove_members_btn):
            widget.setEnabled(editable)
        self.dynamic_note.setVisible(not editable)
        self.rule_btn.setVisible(dl.dynamic)
        rule = api.member_url(dl)
        self.dynamic_note.setText(
            t("dl.dynamic_rule", url=rule) if dl.dynamic and rule else t("dl.dynamic_note")
        )
        tabs = self.card.tabs
        tabs.setTabText(0, f"{t('dl.tab.members')} ({len(dl.members)})")
        tabs.setTabText(1, f"{t('account.aliases')} ({len(dl.aliases)})")
        tabs.setTabText(3, f"{t('dl.tab.owners')} ({len(dl.owners)})")
        self.reload_btn.setEnabled(True)
        self.status.set("ok", t("account.loaded", name=dl.name))
        if hasattr(self.app, "remember"):
            self.app.remember(KIND, dl.name)

    def close_card(self) -> None:
        """Empty the card and the list box (nothing changes on the server)."""
        if self.busy:
            return
        name = self.dl.name if self.dl is not None else ""
        self.clear()
        self.name.clear()
        self.reload_btn.setEnabled(False)
        if name:
            self.status.set("info", t("qt.card_closed", name=name))

    def clear(self) -> None:
        self.dl = None
        for tree in (self.member_tree, self.alias_tree, self.owner_tree):
            tree.clear()
        self.general.set_rows([])
        self.card.reset()
        self.reload_btn.setEnabled(False)

    def _fill_properties(self, dl: DistList) -> None:
        for name, widget in self.props.items():
            value = ", ".join(dl.attrs.get(name, []))
            if isinstance(widget, QCheckBox):
                default = BOOL_DEFAULTS.get(name, False)
                widget.setChecked(value.upper() == "TRUE" if value else default)
            elif isinstance(widget, QPlainTextEdit):
                widget.setPlainText(value)
            else:
                widget.setText(value)

    def wanted_properties(self) -> dict[str, str]:
        """Values in the form; a checkbox still at its default for an unset attribute is
        left out, so saving does not write defaults nobody chose."""
        dl = self.dl
        wanted: dict[str, str] = {}
        for name, widget in self.props.items():
            if isinstance(widget, QCheckBox):
                value = "TRUE" if widget.isChecked() else "FALSE"
                unset = dl is None or not dl.attrs.get(name)
                if unset and widget.isChecked() == BOOL_DEFAULTS.get(name, False):
                    continue
            elif isinstance(widget, QPlainTextEdit):
                value = widget.toPlainText()
            else:
                value = widget.text()
            wanted[name] = value
        return wanted

    def filter_members(self) -> None:
        needle = self.member_filter.text().strip().lower()
        for i in range(self.member_tree.topLevelItemCount()):
            item = self.member_tree.topLevelItem(i)
            item.setHidden(bool(needle) and needle not in item.text(0).lower())

    # -- actions -----------------------------------------------------------------
    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("dl.new"), self.new_list), (t("dl.quick_open"), self.focus_name)]

    def duplicate(self, name: str | None = None) -> None:
        """A new list like ``name`` (or the open one), confirmed as a plan."""
        source = (name or (self.dl.name if self.dl is not None else "")).strip()
        if self.busy or self.profile is None or not source:
            return
        domain = source.partition("@")[2]
        values = ask_duplicate(
            DuplicateDialog(
                self,
                t("dl.dup.title"),
                source,
                [("name", t("dl.dup.name"), "", f"new.list@{domain or 'example.org'}")],
                note=t("dl.dup.note"),
                check=lambda v: validate_email(v["name"], "list") and None,
            )
        )
        if values is None:
            return
        new = str(values["name"])
        self.runner.build(
            lambda c: plans.plan_duplicate(api.get_list(c, source), new), reload=self.load
        )

    def focus_name(self) -> None:
        self.browser.filter.setFocus()
        self.browser.filter.selectAll()

    def plan(self, build: Callable[[SoapClient, DistList], Plan], **kw: Any) -> None:
        """Build from the list as it is now on the server (read again), then confirm."""
        if self.dl is None:
            self.status.set("warning", t("dl.press_load"))
            return
        name = self.dl.name
        kw.setdefault("reload", self.load)
        self.runner.build(lambda c: build(c, api.get_list(c, name)), **kw)

    def members(self, *, add: bool) -> None:
        valid, invalid = api.parse_addresses(self.paste.toPlainText())
        if invalid:
            self.status.set("warning", t("dl.invalid_addresses", items=", ".join(invalid[:10])))
            return
        if not valid:
            self.status.set("warning", t("dl.paste_first"))
            return
        if add:
            self.plan(lambda _c, dl: plans.plan_members(dl, valid, []), after=self.paste.clear)
        else:
            self.plan(lambda _c, dl: plans.plan_members(dl, [], valid), after=self.paste.clear)

    def remove_selected_members(self) -> None:
        chosen = [str(item_data(i)) for i in self.member_tree.selectedItems()]
        if chosen:
            self.plan(lambda _c, dl: plans.plan_members(dl, [], chosen))

    def aliases(self, *, add: bool) -> None:
        alias = self.alias.text()
        if add:
            self.plan(lambda _c, dl: plans.plan_aliases(dl, [alias], []), after=self.alias.clear)
        else:
            self.plan(lambda _c, dl: plans.plan_aliases(dl, [], [alias]), after=self.alias.clear)

    def remove_selected_aliases(self) -> None:
        chosen = [str(item_data(i)) for i in self.alias_tree.selectedItems()]
        if chosen:
            self.plan(lambda _c, dl: plans.plan_aliases(dl, [], chosen))

    def save_properties(self) -> None:
        wanted = self.wanted_properties()
        self.plan(lambda _c, dl: plans.plan_properties(dl, wanted))

    def rename(self) -> None:
        current = self.dl
        if current is None:
            self.status.set("warning", t("dl.press_load"))
            return
        typed = ask_line(self, t("dl.rename"), t("obj.rename_label"), current.name)
        new = (typed or "").strip().lower()
        if not new or new == current.name.lower():
            return
        self.plan(
            lambda _c, found: plans.plan_rename(found, new),
            reload=None,
            after=lambda: self.load(new),
        )

    def change_rule(self) -> None:
        current = self.dl
        if current is None or not current.dynamic:
            return
        typed = ask_line(self, t("dl.rule"), t("dl.f.url"), api.member_url(current))
        if typed is None or not typed.strip():
            return
        try:
            url = api.validate_member_url(typed)
        except ValueError as exc:
            self.status.set("warning", str(exc))
            return
        self.plan(lambda _c, found: plans.plan_member_url(found, url))

    def delete(self) -> None:
        self.plan(lambda _c, dl: plans.plan_delete(dl), after=self.clear, reload=None)

    def new_list(self) -> None:
        if self.busy or self.profile is None:
            return
        dialog = NewListDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        name, attrs = dialog.values
        url = dialog.member_url
        if url:
            make = lambda _c: plans.plan_create_dynamic(name, url, attrs)  # noqa: E731
        else:
            make = lambda _c: plans.plan_create(name, attrs)  # noqa: E731
        self.runner.build(make, reload=self.load)


class NewListDialog(Dialog):
    """``values`` = (name, attrs), or None if cancelled; ``member_url`` is the rule of
    a dynamic list, empty for a static one."""

    FIELDS = (
        ("name", "dl.f.name"),
        ("displayName", "dl.prop.displayName"),
        ("description", "dl.prop.description"),
    )

    def __init__(self, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("dl.new"))
        self.values: tuple[str, dict[str, str]] | None = None
        self.member_url = ""
        form = QFormLayout(self)
        self.entries: dict[str, QLineEdit] = {}
        for key, label in self.FIELDS:
            entry = QLineEdit()
            add_row(form, t(label), entry)
            self.entries[key] = entry
        self.entries["name"].setPlaceholderText("list@example.org")
        self.dynamic = QCheckBox(t("dl.f.dynamic"))
        self.url = QLineEdit()
        self.url.setPlaceholderText(t("dl.f.url_hint"))
        self.url.setEnabled(False)
        self.dynamic.toggled.connect(self.url.setEnabled)
        form.addRow(self.dynamic)
        add_row(form, t("dl.f.url"), self.url)
        form.addRow(muted(t("dl.f.static_note")))
        self.error = StatusLabel()
        form.addRow(self.error)
        buttons = _buttons(self, "account.f.build")
        buttons.accepted.connect(self.collect)
        form.addRow(buttons)

    def collect(self) -> None:
        get = {k: e.text().strip() for k, e in self.entries.items()}
        try:
            name = api.validate_email(get["name"], "list")
        except ValueError as exc:
            self.error.set("danger", str(exc))
            self.entries["name"].setFocus()
            return
        self.member_url = ""
        if self.dynamic.isChecked():
            try:
                self.member_url = api.validate_member_url(self.url.text())
            except ValueError as exc:
                self.error.set("danger", str(exc))
                self.url.setFocus()
                return
        self.values = (name, {k: get[k] for k in ("displayName", "description") if get[k]})
        self.accept()
