"""Mail queue module: browse MTA queues (read-only); hold / release / requeue / delete /
flush only with write mode, confirmation, dry run and audit log."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "queue"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.queue.gui import QueueTab

    tab = QueueTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.queue.qt import QueuePage

    return QueuePage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="queue.title",
    description_key="queue.description",
    requires_admin=True,
    required_rights=("global admin",),
    writes=True,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
