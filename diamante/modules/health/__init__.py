"""Health & monitoring module (read-only): server health, services, mail queues, quota."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "health"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.health.qt import HealthPage

    return HealthPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="health.title",
    description_key="health.description",
    requires_admin=True,
    global_only=True,
    required_rights=("global admin",),
    writes=False,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
