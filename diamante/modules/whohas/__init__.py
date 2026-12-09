"""Who-has-access module (read-only): grants, shares, owners and members of an account, a
distribution list or a folder, with group grantees optionally expanded to people."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "whohas"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.whohas.gui import WhoHasTab

    tab = WhoHasTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.whohas.qt import WhoHasPage

    return WhoHasPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="who.title",
    description_key="who.description",
    requires_admin=True,
    required_rights=("global admin (GetGrants needs the right to view grants)",),
    writes=False,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
