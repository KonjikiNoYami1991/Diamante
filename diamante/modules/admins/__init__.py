"""Administrators module: who administers the server (GetAllAdminAccounts: global and
delegated administrators), and giving or taking away global administration on an
account (ModifyAccount ``zimbraIsAdminAccount``, through the usual plan: confirmation,
dry run, audit). Global administrators only."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "admins"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.admins.qt import AdminsPage

    return AdminsPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="adm.title",
    description_key="adm.description",
    requires_admin=True,
    required_rights=("global admin",),
    writes=True,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
