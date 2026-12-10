"""Logins and lockouts module: accounts locked out by failed logins (and unlocking
them), passwords expired or expiring, accounts never used or inactive, open sessions
(and ending a user's web sessions)."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "logins"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.logins.qt import LoginsPage

    return LoginsPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="logins.title",
    description_key="logins.description",
    requires_admin=True,
    required_rights=("global admin, or domain admin for its own domains",),
    writes=True,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
