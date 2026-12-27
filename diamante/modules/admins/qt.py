"""Administrators page (Qt): every global and delegated administrator in a table (kind,
status and last sign-in in words), with "Make a global administrator" and "Take away
global administration" as confirmed plans. A double click opens the account card."""

from __future__ import annotations

from typing import Any

from diamante.core.i18n import t
from diamante.modules.accounts import api as accounts_api
from diamante.modules.admins import api, plans
from diamante.qt.dialogs import ask_line
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    fit_columns,
    item_data,
    make_tree,
    mark,
    set_tree_menu,
    tree_item,
)
from diamante.qt.plans import PlanRunner
from diamante.qt.widgets import muted


def kind_text(admin: api.Admin) -> str:
    if admin.is_global:
        return t("adm.kind.global")
    return t("adm.kind.delegated") if admin.is_delegated else t("adm.kind.other")


class AdminsPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "adm.title")
        self.admins: list[api.Admin] = []
        self.root.addLayout(
            self.row(
                self.primary(self.button("adm.load", self.load)),
                self.button("adm.grant", self.grant),
                self.danger(self.button("adm.revoke", self.revoke)),
            )
        )
        note = muted(t("adm.note"))
        note.setWordWrap(True)
        self.root.addWidget(note)
        self.tree = make_tree(
            [
                t("adm.col.account"),
                t("adm.col.name"),
                t("adm.col.kind"),
                t("dom.col.status"),
                t("adm.col.last"),
            ],
            empty=t("adm.press_load"),
        )
        self.tree.setAccessibleName(t("adm.title"))
        self.tree.itemActivated.connect(lambda item, _c: self._open(item_data(item)))
        set_tree_menu(self.tree, self._menu)
        self.root.addWidget(self.tree, 1)
        self.results_group, self.results = self.results_box()
        self.root.addWidget(self.results_group)
        self.root.addWidget(self.write_bar("adm.read_only_hint"))
        self.root.addWidget(self.status)
        self.runner = PlanRunner(self, self.results)

    def load(self) -> None:
        if self.busy or self.profile is None:
            return

        def work() -> list[api.Admin]:
            try:
                return api.list_admins(self.client())
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.listed, text=t("adm.loading"), failed_key="queue.error")

    def listed(self, admins: list[api.Admin]) -> None:
        self.admins = admins
        self.tree.clear()
        for a in admins:
            state = t(f"account.state.{a.status}") if a.status else ""
            last = f"{a.last_logon.astimezone():%Y-%m-%d %H:%M}" if a.last_logon else t("adm.never")
            kind = "warning" if a.status and a.status != "active" else None
            row = (a.name, a.display, kind_text(a), state, last)
            self.tree.addTopLevelItem(mark(tree_item(row, a.id), kind))
        fit_columns(self.tree)
        count = sum(a.is_global for a in admins)
        self.status.set("ok", t("adm.listed", total=len(admins), count=count))

    def _selected(self) -> api.Admin | None:
        items = self.tree.selectedItems()
        chosen = item_data(items[0]) if len(items) == 1 else None
        return next((a for a in self.admins if a.id == chosen), None)

    def _menu(self) -> list[MenuEntry]:
        admin = self._selected()
        if admin is None:
            return []
        return [
            (t("qt.open_account"), lambda: self._open(admin.id), False),
            (t("adm.revoke"), self.revoke, True),
        ]

    def _open(self, account_id: Any) -> None:
        admin = next((a for a in self.admins if a.id == account_id), None)
        if admin is not None and hasattr(self.app, "open_object"):
            self.app.open_object("account", admin.name)

    def grant(self) -> None:
        if self.busy or self.profile is None:
            return
        typed = ask_line(self, t("adm.grant"), t("adm.grant_label"))
        if typed is None or not typed.strip():
            return
        try:
            name = accounts_api.validate_email(typed.strip().lower(), "account")
        except ValueError as exc:
            self.status.set("warning", str(exc))
            return

        def build(client: Any) -> Any:  # the account and the list as they are now
            account = accounts_api.get_account(client, name, ("displayName",))
            return plans.plan_grant(account.name, account.id, api.list_admins(client))

        self.runner.build(build, reload=None, after=self.load)

    def revoke(self) -> None:
        admin = self._selected()
        if self.busy or self.profile is None:
            return
        if admin is None:
            self.status.set("warning", t("adm.choose"))
            return
        signed_in = self.profile.username

        def build(client: Any) -> Any:
            return plans.plan_revoke(admin, api.list_admins(client), signed_in)

        self.runner.build(build, reload=None, after=self.load)

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("adm.quick"), self.load)]
