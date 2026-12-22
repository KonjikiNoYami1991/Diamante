"""Servers and global configuration module: every setting an administrator can give
the global configuration or a server, one by one in its group, with where its value
comes from (GetAllConfig / GetServer; ModifyConfig / ModifyServer through the usual
plan: confirmation, dry run, audit). Global administrators only."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "servers"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.servers.qt import ServersPage

    return ServersPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="srv.title",
    description_key="srv.description",
    requires_admin=True,
    required_rights=("global admin",),
    writes=True,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
