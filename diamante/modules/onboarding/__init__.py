"""Onboarding module: a new employee from a template (class of service, lists,
attributes, address and aliases, signature, access to shared mailboxes) as one plan to
confirm. Templates are kept per profile on this computer, without secrets."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "onboarding"


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.onboarding.qt import OnboardingPage

    return OnboardingPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="onb.title",
    description_key="onb.description",
    requires_admin=True,
    required_rights=("global admin, or domain admin for its own domains",),
    writes=True,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
