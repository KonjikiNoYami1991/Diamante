"""Account lifecycle module: look up accounts (read-only); create, modify, lock, aliases,
distribution lists, password reset and the offboarding wizard only with write mode,
confirmation, dry run and audit log."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "accounts"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.accounts.qt import AccountsPage

    return AccountsPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="account.title",
    description_key="account.description",
    requires_admin=True,
    required_rights=("global admin, or domain admin for its own domains",),
    writes=True,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
