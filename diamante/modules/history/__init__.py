"""History module: health measures (queues, services, mailbox quotas) recorded locally over
time, trend charts, and an estimate of when each mailbox will reach its quota. The
server is only read; the history lives in a local SQLite file per profile."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "history"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.history.gui import HistoryTab

    tab = HistoryTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.history.qt import HistoryPage

    return HistoryPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="hist.title",
    description_key="hist.description",
    requires_admin=True,
    required_rights=(
        "admin (GetServiceStatus, GetMailQueueInfo, GetQuotaUsage, as the Health module)",
    ),
    writes=False,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
