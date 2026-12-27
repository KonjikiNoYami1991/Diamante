"""Feature module registry.

Each feature package (health, queue, accounts...) registers a :class:`ModuleInfo`.
The GUI shows a module tab only if the module is enabled in the active profile and the
logged-in account has the required rights; the CLI mounts its Typer sub-app.
Built-in modules are registered by :func:`load_builtin_modules` (plain static
imports: no plugin code is discovered or loaded from disk at runtime).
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
    # server-wide data a delegated admin cannot read (queues, services, statistics):
    # the page shows the reason instead of failing on every request
    global_only: bool = False
    qt_factory: Callable[..., Any] | None = None  # (parent, main window) -> QWidget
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


def load_builtin_modules() -> list[ModuleInfo]:
    """Register the modules shipped with Diamante (idempotent)."""
    from diamante.modules import (
        accounts,
        admins,
        audit_reports,
        bulk,
        calendar,
        compare,
        doctor,
        domains,
        finder,
        health,
        history,
        lists,
        logins,
        mailbox,
        onboarding,
        queue,
        resources,
        reverse,
        servers,
        signatures,
        watcher,
        whohas,
    )

    for module in (
        health,
        history,
        queue,
        accounts,
        onboarding,
        logins,
        lists,
        resources,
        bulk,
        signatures,
        mailbox,
        watcher,
        calendar,
        compare,
        domains,
        servers,
        admins,
        whohas,
        reverse,
        finder,
        doctor,
        audit_reports,
    ):
        if module.MODULE_ID not in _REGISTRY:
            module.register_module()
    return all_modules()
