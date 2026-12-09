"""Institutional signatures: templates filled from directory attributes, previewed
read-only, then pushed to many mailboxes through delegated access (write mode,
confirmation, dry run, audit log)."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "signatures"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.signatures.gui import SignaturesTab

    tab = SignaturesTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.signatures.qt import SignaturesPage

    return SignaturesPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="sig.title",
    description_key="sig.description",
    requires_admin=True,
    required_rights=("global admin (delegated authentication)",),
    writes=True,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
