"""Bulk module (write mode): granular alignment of accounts, lists, classes of service
and calendar shares with a source object, account cloning, bulk changes from a CSV."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "bulk"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.bulk.gui import BulkTab

    tab = BulkTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.bulk.qt import BulkPage

    return BulkPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="bulk.title",
    description_key="bulk.description",
    requires_admin=True,
    required_rights=(
        "global admin, or domain admin for its own domains",
        "delegated access (DelegateAuth) to align calendar shares",
    ),
    writes=True,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
