"""Which domains a profile's lists show: every domain, or a delegated admin's own.

The SOAP API reference (4.36.3) does not say whether ``GetAllDomainsRequest`` already
returns only the domains a delegated administrator has rights on, so Diamante keeps to
the domains found by the role detection (``GetAllEffectiveRights``, see
:mod:`diamante.core.role`). When the server already limits the list this changes
nothing. No limit for a global admin, for a delegated admin with rights on every
domain, or when the rights could not be read (then the whole list is shown, and said).
Not yet verified on a real server.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, TypeVar

from diamante.core.i18n import t

T = TypeVar("T")


@dataclass(frozen=True)
class DomainScope:
    domains: tuple[str, ...] | None = None  # None: no limit
    unknown: bool = False  # delegated, rights not read: no limit, but say so

    @property
    def limited(self) -> bool:
        return self.domains is not None

    def allows(self, domain: str) -> bool:
        return self.domains is None or domain.strip().lower() in self.domains

    def keep(self, items: Iterable[T], name: Callable[[T], str] = str) -> list[T]:
        """The items whose domain (``name(item)``) is in the scope, in their order."""
        return [item for item in items if self.allows(name(item))]

    def note(self) -> str | None:
        """One line for the pages and the CLI; ``None`` when there is nothing to say."""
        if self.domains is not None:
            return t("scope.limited", domains=", ".join(self.domains))
        if self.unknown:
            return t("scope.unknown")
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "limited": self.limited,
            "domains": list(self.domains or []),
            "unknown": self.unknown,
        }


def scope_of(profile: Any) -> DomainScope:
    """The domain scope of a profile (any object with the role fields)."""
    if getattr(profile, "detected_role", None) != "delegated":
        return DomainScope()
    if getattr(profile, "role_all_domains", False):
        return DomainScope()
    domains = tuple(sorted({d.lower() for d in getattr(profile, "role_domains", []) or []}))
    if not domains:
        return DomainScope(unknown=True)
    return DomainScope(domains=domains)
