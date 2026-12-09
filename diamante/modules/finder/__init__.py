"""Finder module (read-only): search accounts, lists, aliases and resources at once, find
whose an address is, detect alias conflicts and open nested distribution lists."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "finder"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.finder.gui import FinderTab

    tab = FinderTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.finder.qt import FinderPage

    return FinderPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="find.title",
    description_key="find.description",
    requires_admin=True,
    required_rights=("admin (SearchDirectory; domain admins see only their domains)",),
    writes=False,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
