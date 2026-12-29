"""Calendar resources page (Qt): every resource (rooms and equipment) in a table, and a
resource card with Booking, Place, Contact and General tabs. Loading is read-only. Every
change (create, properties, delete) is a plan built from the resource as it is now on
the server, confirmed step by step and run or dry-run in the background (write mode,
audit log). Who may book a resource is not changed here (no documented attribute)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSplitter,
    QWidget,
)

from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules.accounts.plans import Plan
from diamante.modules.accounts.qt import _buttons
from diamante.modules.resources import MODULE_ID, api, plans
from diamante.modules.resources.api import Resource
from diamante.qt.card import AttributeTable, CardStart, ObjectCard
from diamante.qt.dialogs import Dialog, ask_line
from diamante.qt.objects import DuplicateDialog, ask_duplicate, object_entries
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

KIND = "resource"
TABS = ("booking", "place", "contact")


def badges(resource: Resource) -> list[tuple[str, str]]:
    out = [("info", t(f"res.type.{resource.type}"))] if resource.type in api.TYPES else []
    if not resource.flag("zimbraCalResAutoAcceptDecline"):
        out.append(("warning", t("res.badge.manual")))
    if resource.flag("zimbraCalResAutoDeclineRecurring"):
        out.append(("info", t("res.badge.no_recurring")))
    status = resource.get("zimbraAccountStatus")
    if status and status != "active":
        out.append(("danger", t(f"account.state.{status}")))
    return out


class ResourcesPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "res.title")
        self.resource: Resource | None = None
        self.resources: list[Resource] = []

        self.name = QLineEdit()
        self.name.setPlaceholderText("room@example.org")
        self.name.setMinimumWidth(280)
        self.name.setClearButtonEnabled(True)
        self.name.setAccessibleName(t("res.resource"))
        self.name.returnPressed.connect(lambda: self.load())
        label = QLabel(t("res.resource"))
        label.setBuddy(self.name)
        self.domain = QLineEdit()
        self.domain.setPlaceholderText("example.org")
        self.domain.setClearButtonEnabled(True)
        self.domain.setAccessibleName(t("res.domain"))
        self.domain.returnPressed.connect(lambda: self.list_all())
        domain_label = QLabel(t("res.domain"))
        domain_label.setBuddy(self.domain)
        self.reload_btn = self.button("account.reload", lambda: self.reload())
        self.root.addLayout(
            self.row(
                label,
                self.name,
                self.primary(self.button("account.load", lambda: self.load())),
                self.reload_btn,
                self.button("res.new", self.new_resource),
            )
        )
        self.root.addLayout(
            self.row(domain_label, self.domain, self.button("res.list_all", self.list_all))
        )

        self.table = make_tree(
            [t("res.col.name"), t("res.col.type"), t("res.col.display"), t("res.col.place")]
        )
        self.table.setAccessibleName(t("res.all"))
        for column in range(self.table.columnCount() - 1):  # headers readable when empty
            self.table.resizeColumnToContents(column)
        self.table.itemActivated.connect(lambda item, _col: self.load(str(item_data(item))))
        set_tree_menu(self.table, self._table_menu)

        self.start_panel = CardStart(
            t("res.press_load"), lambda name: self.load(name), app=app, kind=KIND
        )
        self.card = ObjectCard(
            t("res.press_load"), on_close=self.close_card, start=self.start_panel
        )
        if hasattr(app, "register_duplicator"):
            app.register_duplicator(KIND, MODULE_ID, self.duplicate)
        self.card.add_object_actions(app, KIND, lambda: self.resource.name if self.resource else "")
        self.card.add_action(self.button("res.rename", self.rename))
        self.card.add_action(self.danger(self.button("res.delete", self.delete)))
        self.card.end_actions()
        self.props: dict[str, QLineEdit | QCheckBox] = {}
        for tab in TABS:
            self.card.add_tab(self._properties_tab(tab), t(f"res.tab.{tab}"))
        self.general = AttributeTable()
        self.card.add_tab(self.general, t("account.tab.general"))

        top = QSplitter(Qt.Orientation.Horizontal)
        top.addWidget(self.table)
        top.addWidget(self.card)
        top.setSizes([400, 600])
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(top)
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
    def _properties_tab(self, tab: str) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)
        for name, kind, where in api.PROPERTY_ATTRS:
            if where != tab:
                continue
            label = t(f"res.prop.{name}")
            if kind == "bool":
                box = QCheckBox(label)
                box.setAccessibleName(label)
                form.addRow("", box)
                self.props[name] = box
                continue
            entry = QLineEdit()
            if kind in ("int", "percent"):
                entry.setPlaceholderText("0" if kind == "int" else "0-100")
            elif kind == "email":
                entry.setPlaceholderText("facilities@example.org")
            elif name == "zimbraLocale":
                entry.setPlaceholderText("it_IT")
            add_row(form, label, entry)
            self.props[name] = entry
        note = muted(t(f"res.note.{tab}"))
        note.setWordWrap(True)
        form.addRow(note)
        form.addRow("", self.row(self.primary(self.button("res.save", self.save_properties))))
        return widget

    # -- menus -------------------------------------------------------------------
    def _table_menu(self) -> list[MenuEntry]:
        items = self.table.selectedItems()
        if len(items) != 1:
            return []
        name = str(item_data(items[0]))
        return object_entries(self.app, KIND, name) or [
            (t("res.open"), lambda: self.load(name), False)
        ]

    # -- load --------------------------------------------------------------------
    def list_all(self) -> None:
        if self.busy or self.profile is None:
            return
        domain = self.domain.text().strip() or None

        def work() -> list[Resource]:
            try:
                return api.all_resources(self.client(), domain)
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.listed, text=t("queue.loading"), failed_key="queue.error")

    def listed(self, resources: list[Resource]) -> None:
        self.resources = resources
        self.table.clear()
        for r in resources:
            kind = t(f"res.type.{r.type}") if r.type in api.TYPES else r.type
            row = (r.name, kind, r.get("displayName") or "", r.place)
            self.table.addTopLevelItem(tree_item(row, r.name))
        fit_columns(self.table)
        self.status.set("ok", t("res.listed", count=len(resources)))

    def load(self, name: str | None = None) -> None:
        name = (name or self.name.text()).strip()
        if self.busy or self.profile is None or not name:
            return
        self.name.setText(name)

        def work() -> Resource:
            try:
                return api.get_resource(self.client(), name)
            except ValueError:
                raise
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.loaded, text=t("queue.loading"), failed_key="queue.error")

    def reload(self) -> None:
        if self.resource is not None:
            self.load(self.resource.name)

    def loaded(self, resource: Resource) -> None:
        self.resource = resource
        sub = [resource.get("displayName") or "", resource.place]
        capacity = resource.get("zimbraCalResCapacity")
        if capacity:
            sub.append(t("res.capacity", count=capacity))
        self.card.set_header(resource.name, " · ".join(x for x in sub if x), badges(resource))
        self._fill_properties(resource)
        rows = [("ID", resource.id)]
        rows += [(k, ", ".join(v)) for k, v in sorted(resource.attrs.items())]
        self.general.set_rows(rows)
        self.reload_btn.setEnabled(True)
        self.status.set("ok", t("account.loaded", name=resource.name))
        if hasattr(self.app, "remember"):
            self.app.remember(KIND, resource.name)

    def close_card(self) -> None:
        """Empty the card and the resource box (nothing changes on the server)."""
        if self.busy:
            return
        name = self.resource.name if self.resource is not None else ""
        self.clear()
        self.name.clear()
        if name:
            self.status.set("info", t("qt.card_closed", name=name))

    def clear(self) -> None:
        self.resource = None
        self.general.set_rows([])
        self.card.reset()
        self.reload_btn.setEnabled(False)

    def _fill_properties(self, resource: Resource) -> None:
        for name, widget in self.props.items():
            if isinstance(widget, QCheckBox):
                widget.setChecked(resource.flag(name))
            else:
                widget.setText(", ".join(resource.attrs.get(name, [])))

    def wanted_properties(self) -> dict[str, str]:
        """Values in the form; a checkbox still at its default for an unset attribute is
        left out, so saving does not write defaults nobody chose."""
        r = self.resource
        wanted: dict[str, str] = {}
        for name, widget in self.props.items():
            if isinstance(widget, QCheckBox):
                unset = r is None or not r.attrs.get(name)
                if unset and widget.isChecked() == api.BOOL_DEFAULTS.get(name, False):
                    continue
                wanted[name] = "TRUE" if widget.isChecked() else "FALSE"
            else:
                wanted[name] = widget.text()
        return wanted

    # -- actions -----------------------------------------------------------------
    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("res.new"), self.new_resource), (t("res.quick_open"), self.focus_name)]

    def duplicate(self, name: str | None = None) -> None:
        """A new resource like ``name`` (or the open one), confirmed as a plan."""
        source = (name or (self.resource.name if self.resource is not None else "")).strip()
        if self.busy or self.profile is None or not source:
            return
        domain = source.partition("@")[2]
        values = ask_duplicate(
            DuplicateDialog(
                self,
                t("res.dup.title"),
                source,
                [
                    ("name", t("res.dup.name"), "", f"new.room@{domain or 'example.org'}"),
                    ("display", t("res.dup.display"), "", ""),
                ],
                note=t("res.dup.note"),
                check=lambda v: None if v["display"] else t("rsp.err.display_name"),
            )
        )
        if values is None:
            return
        new, display = str(values["name"]), str(values["display"])
        self.runner.build(
            lambda c: plans.plan_duplicate(api.get_resource(c, source), new, display),
            reload=self.load,
        )

    def focus_name(self) -> None:
        self.name.setFocus()
        self.name.selectAll()

    def plan(self, build: Callable[[SoapClient, Resource], Plan], **kw: Any) -> None:
        """Build from the resource as it is now on the server (read again), then confirm."""
        if self.resource is None:
            self.status.set("warning", t("res.press_load"))
            return
        name = self.resource.name
        kw.setdefault("reload", self.load)
        self.runner.build(lambda c: build(c, api.get_resource(c, name)), **kw)

    def save_properties(self) -> None:
        wanted = self.wanted_properties()
        try:
            for key, value in wanted.items():
                api.check_value(key, value)
        except ValueError as exc:
            self.status.set("warning", str(exc))
            return
        self.plan(lambda _c, r: plans.plan_properties(r, wanted))

    def rename(self) -> None:
        current = self.resource
        if current is None:
            self.status.set("warning", t("res.press_load"))
            return
        typed = ask_line(self, t("res.rename"), t("obj.rename_label"), current.name)
        new = (typed or "").strip().lower()
        if not new or new == current.name.lower():
            return
        self.plan(
            lambda _c, found: plans.plan_rename(found, new),
            reload=None,
            after=lambda: self.load(new),
        )

    def delete(self) -> None:
        self.plan(lambda _c, r: plans.plan_delete(r), after=self.clear, reload=None)

    def new_resource(self) -> None:
        if self.busy or self.profile is None:
            return
        dialog = NewResourceDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        name, res_type, display, attrs = dialog.values
        self.runner.build(
            lambda _c: plans.plan_create(name, res_type, display, attrs), reload=self.load
        )


class NewResourceDialog(Dialog):
    """``values`` = (name, type, display name, attrs), or None if cancelled."""

    EXTRA = ("zimbraCalResCapacity", "zimbraCalResSite", "zimbraCalResBuilding",
             "zimbraCalResFloor", "zimbraCalResRoom", "zimbraCalResContactEmail")  # fmt: skip

    def __init__(self, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("res.new"))
        self.values: tuple[str, str, str, dict[str, str]] | None = None
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setPlaceholderText("room@example.org")
        add_row(form, t("res.f.name"), self.name)
        self.type = QComboBox()
        for res_type in api.TYPES:
            self.type.addItem(t(f"res.type.{res_type}"), res_type)
        add_row(form, t("res.col.type"), self.type)
        self.display = QLineEdit()
        add_row(form, t("res.prop.displayName"), self.display)
        self.entries: dict[str, QLineEdit] = {}
        for key in self.EXTRA:
            entry = QLineEdit()
            add_row(form, t(f"res.prop.{key}"), entry)
            self.entries[key] = entry
        form.addRow(muted(t("res.f.note")))
        self.error = StatusLabel()
        form.addRow(self.error)
        buttons = _buttons(self, "account.f.build")
        buttons.accepted.connect(self.collect)
        form.addRow(buttons)

    def collect(self) -> None:
        try:
            name = api.validate_email(self.name.text(), "resource")
        except ValueError as exc:
            self.error.set("danger", str(exc))
            self.name.setFocus()
            return
        display = self.display.text().strip()
        if not display:
            self.error.set("danger", t("res.f.need_display"))
            self.display.setFocus()
            return
        attrs = {}
        for key, entry in self.entries.items():
            try:
                value = api.check_value(key, entry.text())
            except ValueError as exc:
                self.error.set("danger", str(exc))
                entry.setFocus()
                return
            if value:
                attrs[key] = value
        self.values = (name, str(self.type.currentData()), display, attrs)
        self.accept()
