"""Role detection: is the account of a profile a global admin, a delegated admin or a user?

Carbonio's admin ``AuthResponse`` carries no role (only ``authToken``, ``lifetime``,
``csrfToken``), so the role is found in steps (SOAP API reference 4.36.3):

1. admin ``AuthRequest`` (urn:zimbraAdmin) on the admin port. A non-admin account is
   refused (``service.PERM_DENIED``), and the admin port may simply be closed to it.
2. ``GetAccountRequest`` on the account itself, attributes ``zimbraIsAdminAccount``
   (global administrator) and ``zimbraIsDelegatedAdminAccount`` (delegated
   administrator). A delegated admin may lack the right to read its own account: an
   admin login that succeeds but cannot read itself is taken as delegated.
3. delegated admins only: ``GetAllEffectiveRightsRequest`` with the account itself as
   grantee (``type="usr" by="name"``). The response lists, per target type, the rights
   on ``all`` entries, ``inDomains`` (domain names) and single ``entries``; Diamante
   keeps the domains and the number of rights, for the diagnosis and the scope shown.
4. when the admin login fails: account ``AuthRequest`` (urn:zimbraAccount) on the user
   port. Success means a plain user.

Nothing here changes anything on the server; tokens stay in memory and are dropped.
Not yet verified on a real server.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import requests

from diamante.core.auth import NS_ADMIN
from diamante.core.errors import (
    DiamanteError,
    PermissionDenied,
    TwoFactorRequired,
    error_kind,
)
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_list, attrs_dict, first

ROLE_ATTRS = ("zimbraIsAdminAccount", "zimbraIsDelegatedAdminAccount")
# target types whose entries live inside a domain (their inDomains name the domains)
DOMAIN_TARGETS = ("account", "calresource", "dl", "group", "domain")


class Role(StrEnum):
    GLOBAL = "global"
    DELEGATED = "delegated"
    USER = "user"

    @property
    def is_admin(self) -> bool:
        return self is not Role.USER


@dataclass(frozen=True)
class TargetRights:
    """Rights of the grantee on one target type (``account``, ``domain``, ``server``...)."""

    type: str
    on_all: int = 0  # rights on every entry of this type
    domains: tuple[str, ...] = ()  # entries in these domains
    entries: tuple[str, ...] = ()  # single entries
    rights: int = 0  # distinct right names in total


@dataclass(frozen=True)
class RoleReport:
    ok: bool
    role: Role | None = None
    account: str = ""
    message: str = ""
    error_kind: str | None = None  # same kinds as ConnectionReport
    rights_known: bool = False  # GetAllEffectiveRights answered (delegated only)
    rights_error: str | None = None
    targets: tuple[TargetRights, ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = ()  # how the role was found, step by step (no secrets)

    @property
    def domains(self) -> tuple[str, ...]:
        """Domains where the delegated admin holds rights (sorted, unique)."""
        names = set()
        for target in self.targets:
            if target.type in DOMAIN_TARGETS:
                names.update(target.domains)
            if target.type == "domain":
                names.update(target.entries)
        return tuple(sorted(names))

    @property
    def all_domains(self) -> bool:
        """Rights on every entry of a type that lives in domains (accounts, lists...):
        the delegated admin's lists are not limited to :attr:`domains`."""
        return any(t.on_all for t in self.targets if t.type in DOMAIN_TARGETS)

    @property
    def global_targets(self) -> tuple[str, ...]:
        """Target types with rights on every entry (``all``), e.g. ``server``."""
        return tuple(sorted(t.type for t in self.targets if t.on_all))

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "role": self.role.value if self.role else None,
            "account": self.account,
            "message": self.message,
            "error_kind": self.error_kind,
            "rights_known": self.rights_known,
            "rights_error": self.rights_error,
            "domains": list(self.domains),
            "all_domains": self.all_domains,
            "global_targets": list(self.global_targets),
            "targets": [
                {
                    "type": t.type,
                    "rights_on_all": t.on_all,
                    "domains": list(t.domains),
                    "entries": list(t.entries),
                    "rights": t.rights,
                }
                for t in self.targets
            ],
            "notes": list(self.notes),
        }


def _right_names(info: Any) -> set[str]:
    names = set()
    for node in as_list(info):
        if isinstance(node, dict):
            for right in as_list(node.get("right")):
                if isinstance(right, dict) and right.get("n"):
                    names.add(str(right["n"]))
    return names


def _attrs_any(info: Any) -> bool:
    """True when the rights info lets the grantee read or set attributes."""
    for node in as_list(info):
        if not isinstance(node, dict):
            continue
        for key in ("setAttrs", "getAttrs"):
            for attrs in as_list(node.get(key)):
                if isinstance(attrs, dict) and (as_bool(attrs.get("all")) or attrs.get("a")):
                    return True
    return False


def parse_effective_rights(response: dict[str, Any]) -> tuple[TargetRights, ...]:
    """``GetAllEffectiveRightsResponse`` -> one :class:`TargetRights` per target type."""
    out = []
    for target in as_list(response.get("target")):
        if not isinstance(target, dict) or not target.get("type"):
            continue
        all_rights = _right_names(target.get("all"))
        on_all = len(all_rights) or (1 if _attrs_any(target.get("all")) else 0)
        names = set(all_rights)
        domains: set[str] = set()
        for block in as_list(target.get("inDomains")):
            if not isinstance(block, dict):
                continue
            rights = _right_names(block.get("rights"))
            if not rights and not _attrs_any(block.get("rights")):
                continue
            names |= rights
            for d in as_list(block.get("domain")):
                if isinstance(d, dict) and d.get("name"):
                    domains.add(str(d["name"]).lower())
        entries: set[str] = set()
        for block in as_list(target.get("entries")):
            if not isinstance(block, dict):
                continue
            rights = _right_names(block.get("rights"))
            if not rights and not _attrs_any(block.get("rights")):
                continue
            names |= rights
            for e in as_list(block.get("entry")):
                if isinstance(e, dict) and e.get("name"):
                    entries.add(str(e["name"]).lower())
        if not (on_all or domains or entries):
            continue
        out.append(
            TargetRights(
                type=str(target["type"]),
                on_all=on_all,
                domains=tuple(sorted(domains)),
                entries=tuple(sorted(entries)),
                rights=len(names),
            )
        )
    return tuple(sorted(out, key=lambda t: t.type))


def effective_rights(client: SoapClient, account: str) -> tuple[TargetRights, ...]:
    body = {"grantee": {"type": "usr", "by": "name", "_content": account}}
    return parse_effective_rights(client.call("GetAllEffectiveRightsRequest", NS_ADMIN, body))


def _clean(exc: Exception) -> str:
    return str(redact(str(exc)))


def detect_role(
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    session_factory: Callable[[], requests.Session] | None = None,
) -> RoleReport:
    """Find the role of the profile's account. Never raises :class:`DiamanteError`."""
    account = profile.username
    notes: list[str] = []

    def new_session() -> requests.Session | None:
        return session_factory() if session_factory else None

    admin_profile = profile.model_copy(update={"use_admin": True})
    try:
        with SoapClient(admin_profile, password_provider, session=new_session(), retries=0) as c:
            c.login()
            notes.append(tr("admin login: ok"))
            role = Role.DELEGATED
            try:
                resp = c.call(
                    "GetAccountRequest",
                    NS_ADMIN,
                    {
                        "applyCos": 0,
                        "attrs": ",".join(ROLE_ATTRS),
                        "account": {"by": "name", "_content": account},
                    },
                )
                node = next((x for x in as_list(resp.get("account")) if isinstance(x, dict)), {})
                attrs = attrs_dict(node)
                if as_bool(first(attrs, "zimbraIsAdminAccount")):
                    role = Role.GLOBAL
                notes.append(
                    tr(
                        "GetAccount: zimbraIsAdminAccount={is_admin}, "
                        "zimbraIsDelegatedAdminAccount={is_delegated}",
                        is_admin=first(attrs, "zimbraIsAdminAccount") or "-",
                        is_delegated=first(attrs, "zimbraIsDelegatedAdminAccount") or "-",
                    )
                )
            except DiamanteError as exc:
                notes.append(
                    tr("GetAccount on itself refused ({clean}): delegated", clean=_clean(exc))
                )
            if role is Role.GLOBAL:
                return RoleReport(ok=True, role=role, account=account, notes=tuple(notes))
            try:
                targets = effective_rights(c, account)
            except DiamanteError as exc:
                notes.append(tr("GetAllEffectiveRights failed ({clean})", clean=_clean(exc)))
                return RoleReport(
                    ok=True,
                    role=role,
                    account=account,
                    rights_error=_clean(exc),
                    notes=tuple(notes),
                )
            notes.append(
                tr("GetAllEffectiveRights: {count} target types with rights", count=len(targets))
            )
            return RoleReport(
                ok=True,
                role=role,
                account=account,
                rights_known=True,
                targets=targets,
                notes=tuple(notes),
            )
    except TwoFactorRequired as exc:
        return RoleReport(
            ok=False, account=account, message=_clean(exc), error_kind="2fa", notes=tuple(notes)
        )
    except DiamanteError as exc:
        why = tr("not an admin account") if isinstance(exc, PermissionDenied) else _clean(exc)
        notes.append(tr("admin login: {why}", why=why))

    user_profile = profile.model_copy(update={"use_admin": False})
    try:
        with SoapClient(user_profile, password_provider, session=new_session(), retries=0) as c:
            c.login()
    except DiamanteError as exc:
        notes.append(tr("user login: {clean}", clean=_clean(exc)))
        # the user login is the last and most basic attempt: report its failure
        return RoleReport(
            ok=False,
            account=account,
            message=_clean(exc),
            error_kind=error_kind(exc),
            notes=tuple(notes),
        )
    notes.append(tr("user login: ok"))
    return RoleReport(ok=True, role=Role.USER, account=account, notes=tuple(notes))


# --------------------------------------------------------------------------- texts
def role_label(role: str | None) -> str:
    """Short name of a role ("Global admin"...); ``None`` means not verified yet."""
    return t(f"role.{role or 'unknown'}")


def role_summary(
    role: str | None, checked_at: str | None, domains: list[str], *, all_domains: bool = False
) -> str:
    """One line for forms and tooltips: role, its domains, when it was checked."""
    text = role_label(role)
    if role == "delegated":
        if all_domains:
            text += " - " + t("role.all_domains")
        else:
            text += " - " + (
                t("role.domains", domains=", ".join(domains)) if domains else t("role.no_domains")
            )
    if checked_at:
        text += " - " + t("role.checked_at", when=checked_at.replace("T", " ")[:16])
    return text


def connection_text(report: Any) -> str:
    """The "Test connection" success line, with the role when it was detected."""
    found = getattr(report, "role", None)
    mode = role_label(found.role.value) if found and found.role else report.mode
    return t("conn.ok", version=report.version or "?", mode=mode)
