"""Domains and classes of service module (M17h): every domain with its accounts,
account limits and settings, every class of service with who uses it. Settings and
policies can be changed (ModifyDomain / ModifyCos)."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "domains"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.domains.qt import DomainsPage

    return DomainsPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="dom.title",
    description_key="dom.description",
    requires_admin=True,
    required_rights=("global admin, or domain admin for its own domains",),
    writes=True,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
