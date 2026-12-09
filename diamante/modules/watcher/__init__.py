"""Real-time mailbox watcher: WaitSet notifications + catch-up search, built-in rules
(CSV log, export, certified mail register), checkpoint so that no message is processed
twice. Another user's mailbox is watched through delegated access (admin profile, write
mode, confirmation, audit log)."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "watcher"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.watcher.gui import WatcherTab

    tab = WatcherTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.watcher.qt import WatcherPage

    return WatcherPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="watch.title",
    description_key="watch.description",
    requires_admin=False,
    required_rights=("mailbox owner, or global admin (delegated authentication)",),
    writes=False,  # reads only; delegated access still goes through the write gate
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
