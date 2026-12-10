"""Calendar resources module: rooms and equipment in a resource card (booking replies,
place, contact). Reading is read-only; creating, deleting and every change only with
write mode, confirmation, dry run and audit log."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "resources"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.resources.qt import ResourcesPage

    return ResourcesPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="res.title",
    description_key="res.description",
    requires_admin=True,
    required_rights=("global admin, or domain admin for its own domains",),
    writes=True,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
