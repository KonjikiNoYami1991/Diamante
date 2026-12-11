"""Reverse searches module (read-only): starting from a person, what they can open, for
whom they can send, who forwards mail to them and where they appear."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "reverse"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.reverse.qt import ReversePage

    return ReversePage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="rev.title",
    description_key="rev.description",
    requires_admin=True,
    required_rights=(
        "global admin, or domain admin for its own domains "
        "(GetGrants, GetShareInfo, SearchDirectory, GetAccountMembership)",
    ),
    writes=False,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
