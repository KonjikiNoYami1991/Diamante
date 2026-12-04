"""Feature module registry.

Each feature package (health, queue, accounts...) registers a :class:`ModuleInfo`.
The GUI shows a module tab only if the module is enabled in the active profile and the
logged-in account has the required rights; the CLI mounts its Typer sub-app.
No module is registered in M0.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ModuleInfo:
    id: str
    title_key: str  # i18n key
    description_key: str
    requires_admin: bool = True
    required_rights: tuple[str, ...] = ()
    writes: bool = False  # True if the module can change server state
    gui_factory: Callable[..., Any] | None = None  # (parent, context) -> widget
    cli_factory: Callable[[], Any] | None = None  # () -> typer.Typer
    extra: dict[str, Any] = field(default_factory=dict)


_REGISTRY: dict[str, ModuleInfo] = {}


def register(info: ModuleInfo) -> ModuleInfo:
    if info.id in _REGISTRY:
        raise ValueError(f"Module already registered: {info.id}")
    _REGISTRY[info.id] = info
    return info


def unregister(module_id: str) -> None:
    _REGISTRY.pop(module_id, None)


def all_modules() -> list[ModuleInfo]:
    return list(_REGISTRY.values())


def enabled_for(enabled_ids: list[str], *, is_admin: bool) -> list[ModuleInfo]:
    return [
        m for m in _REGISTRY.values() if m.id in enabled_ids and (is_admin or not m.requires_admin)
    ]
