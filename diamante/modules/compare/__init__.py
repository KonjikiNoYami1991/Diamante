"""Compare module (read-only): accounts, classes of service and distribution lists side
by side, also across profiles (e.g. production and test), exportable to XLSX/PDF."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "compare"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.compare.gui import CompareTab

    tab = CompareTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.compare.qt import ComparePage

    return ComparePage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="cmp.title",
    description_key="cmp.description",
    requires_admin=True,
    required_rights=("global admin, or domain admin for its own domains",),
    writes=False,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
