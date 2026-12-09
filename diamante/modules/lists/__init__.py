"""Distribution lists module: a list card with members, aliases, properties and owners.
Reading is read-only; creating, deleting and every change only with write mode,
confirmation, dry run and audit log."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "lists"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.lists.qt import ListsPage

    return ListsPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="dl.title",
    description_key="dl.description",
    requires_admin=True,
    required_rights=("global admin, or domain admin for its own domains",),
    writes=True,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
