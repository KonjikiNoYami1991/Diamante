"""Domains and classes of service (urn:zimbraAdmin).

Reads (M17h):

- ``GetAllDomainsRequest`` / ``GetDomainRequest``: the domains with their attributes
  (status, default class of service, account limits, virtual host names, GAL mode).
- ``GetAllCosRequest`` / ``GetCosRequest``: the classes of service with their attributes.
- ``CountAccountRequest``: accounts of a domain by class of service. The count leaves
  out system resources (``zimbraIsSystemResource=TRUE``) and calendar resources
  (reference 4.36.3), the same accounts the domain limits count.
- ``SearchDirectoryRequest``: who uses a class of service, on request: accounts that
  name it in ``zimbraCOSId`` plus accounts without ``zimbraCOSId`` in the domains whose
  default class of service it is.
- ``GetQuotaUsageRequest`` (Health): the fullest mailboxes of a domain. Carbonio 26.06
  moved to a unified quota (mail, files and chat) and 26.09 removed the "V1" quota APIs;
  whether GetQuotaUsage still answers there is not verified, so its errors are shown,
  never fatal.

Writes (API reference 4.36.3): ``ModifyDomain`` / ``ModifyCos`` (an empty value removes
the attribute), ``CreateDomain`` (``name`` attribute), ``DeleteDomain`` (``id``
attribute), ``CreateCos`` (``name`` element), ``CopyCos`` (``name`` element and the
source in ``cos by="id"``), ``RenameCos`` (``id`` and ``newName`` elements),
``DeleteCos`` (``id`` element). Not yet verified on a real server.

Account limits: ``zimbraDomainMaxAccounts`` (accounts in the domain) and
``zimbraDomainCOSMaxAccounts`` (``cosId:max`` values, accounts of a class of service in
the domain). Only positive limits are counted; an unset or non-positive value is shown
as "no limit" (the meaning of 0 is not documented).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from diamante.core.attrcat import Attr, Values, load
from diamante.core.auth import NS_ADMIN
from diamante.core.errors import DiamanteError
from diamante.core.i18n import tr
from diamante.core.redact import redact
from diamante.core.scope import scope_of
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_int, as_list, attrs_dict, first
from diamante.modules.audit_reports.api import search_accounts
from diamante.modules.finder.api import ldap_escape
from diamante.modules.health.api import QuotaEntry, quota_usage

STATUSES = ("active", "maintenance", "locked", "closed", "suspended", "shutdown")
# Settings shown on the domain card, in this order (all in class "domain").
DOMAIN_SETTINGS = (
    "zimbraDomainStatus",
    "zimbraDomainType",
    "zimbraDomainDefaultCOSId",
    "zimbraDomainMaxAccounts",
    "zimbraDomainCOSMaxAccounts",
    "zimbraVirtualHostname",
    "zimbraPublicServiceHostname",
    "zimbraGalMode",
    "zimbraPrefTimeZoneId",
    "carbonioPublicFreeBusyAllowed",  # since 26.9.0; not set = global configuration
    "description",
    "zimbraNotes",
)
# Policies shown on the class of service card (all in class "cos"). Quota attributes
# are left out: deprecated since 26.9.0 in favour of the unified quota.
COS_SETTINGS = (
    "description",
    "zimbraPasswordMinLength",
    "zimbraPasswordMaxAge",
    "zimbraPasswordLockoutEnabled",
    "zimbraPasswordLockoutMaxFailures",
    "zimbraPasswordLockoutDuration",
    "zimbraMailMessageLifetime",
    "zimbraMailTrashLifetime",
    "zimbraMailSpamLifetime",
    "zimbraFeatureMobileSyncEnabled",
    "zimbraMailHostPool",
    "zimbraNotes",
)
# What the Settings / Policies forms of the cards change. ModifyDomain / ModifyCos
# accept these and the attributes of the catalogues below, nothing else.
DOMAIN_EDITABLE = frozenset(a for a in DOMAIN_SETTINGS if a != "zimbraDomainType")
COS_EDITABLE = frozenset(COS_SETTINGS)
DOMAIN_CATALOG = Path(__file__).with_name("domain.json")


def domain_catalog() -> tuple[Attr, ...]:
    """Every other setting of a domain ("All settings" tab), built by
    ``tools/attr_catalog.py`` from the official attribute table."""
    return load(DOMAIN_CATALOG, "dmn")


def cos_catalog() -> tuple[Attr, ...]:
    """Every other setting of a class of service (same catalogue as the accounts)."""
    from diamante.modules.accounts import features

    return features.catalog(features.COS)


@cache
def domain_allowed() -> frozenset[str]:
    return DOMAIN_EDITABLE | {a.name for a in domain_catalog()}


@cache
def cos_allowed() -> frozenset[str]:
    return COS_EDITABLE | {a.name for a in cos_catalog()}


# Attributes deprecated since 26.9.0 (unified quota): marked when shown.
DEPRECATED = frozenset(
    {
        "zimbraMailQuota",
        "zimbraMailDomainQuota",
        "zimbraDomainAggregateQuota",
        "zimbraDomainAggregateQuotaPolicy",
        "zimbraDomainAggregateQuotaWarnPercent",
        "zimbraDomainAggregateQuotaWarnEmailRecipient",
        "zimbraAggregateQuotaLastUsage",
        "zimbraDomainAdminMaxMailQuota",
    }
)
# The classes of service every server has: never renamed or deleted from Diamante.
BUILT_IN_COS = ("default", "defaultExternal")
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_DOMAIN_NAME = re.compile(rf"^(?:{_LABEL}\.)+{_LABEL}$")
_COS_NAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,253}[A-Za-z0-9])?$")
MEMBER_ATTRS = ("displayName", "zimbraCOSId", "zimbraAccountStatus")
QUOTA_TOP = 20
NO_SYSTEM = "(!(zimbraIsSystemResource=TRUE))"


@dataclass(frozen=True)
class Cos:
    name: str
    id: str
    default: bool = False  # the server's default class of service (isDefaultCos)
    attrs: dict[str, list[str]] = field(default_factory=dict)

    def get(self, attr: str) -> str | None:
        return first(self.attrs, attr)


@dataclass(frozen=True)
class Domain:
    name: str
    id: str
    attrs: dict[str, list[str]] = field(default_factory=dict)

    def get(self, attr: str) -> str | None:
        return first(self.attrs, attr)

    @property
    def status(self) -> str:
        return self.get("zimbraDomainStatus") or ""

    @property
    def alias_of(self) -> str | None:
        """Id of the target domain if this is an alias domain."""
        if self.get("zimbraDomainType") == "alias":
            return self.get("zimbraDomainAliasTargetId") or ""
        return None

    @property
    def default_cos_id(self) -> str:
        return self.get("zimbraDomainDefaultCOSId") or ""

    @property
    def max_accounts(self) -> int | None:
        value = as_int(self.get("zimbraDomainMaxAccounts"), 0)
        return value if value > 0 else None

    @property
    def cos_max(self) -> dict[str, int]:
        """``zimbraDomainCOSMaxAccounts``: class of service id -> positive limit."""
        out: dict[str, int] = {}
        for value in self.attrs.get("zimbraDomainCOSMaxAccounts", []):
            cos_id, _sep, limit = value.rpartition(":")
            number = as_int(limit, 0)
            if cos_id and number > 0:
                out[cos_id] = number
        return out

    @property
    def virtual_hosts(self) -> list[str]:
        return [v for v in self.attrs.get("zimbraVirtualHostname", []) if v]


@dataclass(frozen=True)
class CosCount:
    cos_id: str
    cos_name: str
    count: int


@dataclass(frozen=True)
class Limit:
    """An account limit of a domain (``cos_id`` empty: the whole domain)."""

    domain: str
    cos_id: str
    cos_name: str
    used: int
    max: int
    # mailbox size of the class of service (deprecated zimbraMailQuota, bytes): None
    # when not set or for the whole domain, 0 = unlimited
    size: int | None = None

    @property
    def percent(self) -> float:
        return 100.0 * self.used / self.max if self.max > 0 else 0.0

    @property
    def free(self) -> int:
        return max(self.max - self.used, 0)

    @property
    def over(self) -> int:
        return max(self.used - self.max, 0)

    @property
    def label(self) -> str:
        return self.domain if not self.cos_id else f"{self.domain} [{self.cos_name}]"


@dataclass
class DomainCounts:
    """Accounts of a domain by class of service, or why they could not be counted."""

    domain: str
    counts: list[CosCount] = field(default_factory=list)
    error: str = ""

    @property
    def total(self) -> int:
        return sum(c.count for c in self.counts)

    def of(self, cos_id: str) -> int:
        return sum(c.count for c in self.counts if c.cos_id == cos_id)


@dataclass
class Overview:
    domains: list[Domain]
    cos: list[Cos]
    counts: dict[str, DomainCounts]

    def cos_by_id(self, cos_id: str) -> Cos | None:
        return next((c for c in self.cos if c.id == cos_id), None)

    def cos_name(self, cos_id: str) -> str:
        cos = self.cos_by_id(cos_id)
        return cos.name if cos else cos_id

    def cos_size(self, cos_id: str) -> int | None:
        """Mailbox size of a class of service in bytes (``zimbraMailQuota``, deprecated
        since 26.9 but still how many providers name their sizes): None when not set,
        0 = unlimited."""
        cos = self.cos_by_id(cos_id)
        value = as_int(cos.get("zimbraMailQuota"), -1) if cos else -1
        return value if value >= 0 else None

    def default_cos(self) -> Cos | None:
        return next((c for c in self.cos if c.default), None) or next(
            (c for c in self.cos if c.name == "default"), None
        )

    def effective_default(self, domain: Domain) -> Cos | None:
        """The class of service accounts of ``domain`` get when they name none: the
        domain's default, else the server's default."""
        return self.cos_by_id(domain.default_cos_id) or self.default_cos()

    def usage(self, cos_id: str) -> list[tuple[str, int]]:
        """(domain, accounts) using a class of service, domains with none left out."""
        out = []
        for name in sorted(self.counts):
            count = self.counts[name].of(cos_id)
            if count:
                out.append((name, count))
        return out

    def limits_of_domain(self, domain: Domain) -> list[Limit]:
        return limits_of(domain, self.counts.get(domain.name), self)

    def limits(self) -> list[Limit]:
        return [x for d in self.domains for x in self.limits_of_domain(d)]


# --------------------------------------------------------------------------- parsing
def _cos(node: dict[str, Any]) -> Cos:
    return Cos(
        name=str(node.get("name", "")),
        id=str(node.get("id", "")),
        default=as_bool(node.get("isDefaultCos")),
        attrs=attrs_dict(node),
    )


def _domain(node: dict[str, Any]) -> Domain:
    return Domain(
        name=str(node.get("name", "")), id=str(node.get("id", "")), attrs=attrs_dict(node)
    )


def _nodes(resp: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return [x for x in as_list(resp.get(key)) if isinstance(x, dict)]


# --------------------------------------------------------------------------- requests
def all_domains(client: SoapClient) -> list[Domain]:
    """Every domain the admin may see, with the attributes set on it (a delegated
    admin's own only: :mod:`diamante.core.scope`)."""
    resp = client.call("GetAllDomainsRequest", NS_ADMIN, {"applyConfig": 0})
    domains = sorted((_domain(d) for d in _nodes(resp, "domain")), key=lambda d: d.name)
    return scope_of(getattr(client, "profile", None)).keep(domains, lambda d: d.name)


def get_domain(client: SoapClient, name: str) -> Domain:
    resp = client.call(
        "GetDomainRequest", NS_ADMIN, {"applyConfig": 0, "domain": {"by": "name", "_content": name}}
    )
    nodes = _nodes(resp, "domain")
    if not nodes:
        raise ValueError(tr("Domain not found: {name}", name=name))
    return _domain(nodes[0])


def domain_values(client: SoapClient, name: str, own: Domain | None = None) -> Values:
    """A domain's values for the "All settings" tab: GetDomain with ``applyConfig`` 1
    gives the values in effect (unset ones come from the global configuration), with
    0 only what is set on the domain."""
    own = own or get_domain(client, name)
    resp = client.call(
        "GetDomainRequest", NS_ADMIN, {"applyConfig": 1, "domain": {"by": "name", "_content": name}}
    )
    nodes = _nodes(resp, "domain")
    effective = _domain(nodes[0]).attrs if nodes else dict(own.attrs)
    return Values(effective=dict(effective), own=dict(own.attrs))


def all_cos(client: SoapClient) -> list[Cos]:
    resp = client.call("GetAllCosRequest", NS_ADMIN)
    return sorted((_cos(c) for c in _nodes(resp, "cos")), key=lambda c: c.name)


def server_names_by_id(client: SoapClient) -> dict[str, str]:
    """Server id -> name (``GetAllServers``), to show ``zimbraMailHostPool`` in words;
    empty when the servers cannot be read (the ids are shown then)."""
    try:
        resp = client.call("GetAllServersRequest", NS_ADMIN)
    except DiamanteError:
        return {}
    return {
        str(s["id"]): str(s["name"])
        for s in _nodes(resp, "server")
        if s.get("id") and s.get("name")
    }


def get_cos(client: SoapClient, name: str) -> Cos:
    resp = client.call("GetCosRequest", NS_ADMIN, {"cos": {"by": "name", "_content": name}})
    nodes = _nodes(resp, "cos")
    if not nodes:
        raise ValueError(tr("Class of service not found: {name}", name=name))
    return _cos(nodes[0])


def count_accounts(client: SoapClient, domain: str) -> list[CosCount]:
    """``CountAccountRequest``: accounts of ``domain`` by class of service."""
    resp = client.call(
        "CountAccountRequest", NS_ADMIN, {"domain": {"by": "name", "_content": domain}}
    )
    return [
        CosCount(str(c.get("id", "")), str(c.get("name", "")), as_int(c.get("_content")))
        for c in _nodes(resp, "cos")
    ]


def domain_counts(client: SoapClient, domain: str) -> DomainCounts:
    """Counts of one domain; an error is kept so the other domains are still shown."""
    try:
        return DomainCounts(domain, count_accounts(client, domain))
    except DiamanteError as exc:
        return DomainCounts(domain, error=str(redact(str(exc))))


def overview(client: SoapClient, progress: Callable[[int, int], None] | None = None) -> Overview:
    """Domains, classes of service and accounts by class of service of every domain
    (one ``CountAccountRequest`` per domain; alias domains have no accounts and are not
    counted)."""
    domains = all_domains(client)
    cos = all_cos(client)
    counted = [d for d in domains if d.alias_of is None]
    counts: dict[str, DomainCounts] = {}
    for i, domain in enumerate(counted, 1):
        counts[domain.name] = domain_counts(client, domain.name)
        if progress:
            progress(i, len(counted))
    return Overview(domains, cos, counts)


def limits_of(domain: Domain, counts: DomainCounts | None, view: Overview) -> list[Limit]:
    if counts is None or counts.error:
        return []
    out = []
    if domain.max_accounts:
        out.append(Limit(domain.name, "", "", counts.total, domain.max_accounts))
    for cos_id, limit in sorted(domain.cos_max.items(), key=lambda x: view.cos_name(x[0])):
        out.append(
            Limit(
                domain.name,
                cos_id,
                view.cos_name(cos_id),
                counts.of(cos_id),
                limit,
                view.cos_size(cos_id),
            )
        )
    return out


@dataclass(frozen=True)
class Member:
    name: str
    domain: str
    display: str
    status: str
    inherited: bool  # no zimbraCOSId: the class of service comes from the domain default


def cos_members(
    client: SoapClient, cos: Cos, view: Overview, *, max_results: int = 5000
) -> tuple[list[Member], bool]:
    """Accounts using ``cos``: those naming it, and those naming none in the domains
    whose default it is. Returns (members, truncated). System resources are left out,
    as ``CountAccountRequest`` does (calendar resources are not accounts here)."""
    found: list[Member] = []

    def add(items: Iterable[Any], inherited: bool) -> bool:
        for a in items:
            if len(found) >= max_results:
                return True
            found.append(
                Member(
                    a.name,
                    a.name.rpartition("@")[2],
                    first(a.attrs, "displayName") or "",
                    first(a.attrs, "zimbraAccountStatus") or "",
                    inherited,
                )
            )
        return False

    named = f"(&(zimbraCOSId={ldap_escape(cos.id)}){NO_SYSTEM})"
    if add(search_accounts(client, query=named, attrs=MEMBER_ATTRS), False):
        return found, True
    for domain in view.domains:
        if domain.alias_of is not None:
            continue
        default = view.effective_default(domain)
        if default is None or default.id != cos.id:
            continue
        none = f"(&(!(zimbraCOSId=*)){NO_SYSTEM})"
        items = search_accounts(client, domain=domain.name, query=none, attrs=MEMBER_ATTRS)
        if add(items, True):
            return found, True
    found.sort(key=lambda m: (m.domain, m.name))
    return found, False


def fullest(client: SoapClient, domain: str, top: int = QUOTA_TOP) -> list[QuotaEntry]:
    """The ``top`` fullest mailboxes of a domain (GetQuotaUsage, by percent used); when
    none has a quota limit (unlimited, or the unified quota of 26.06+ that GetQuotaUsage
    does not give), the ``top`` largest by space used (sortBy totalUsed)."""
    accounts = quota_usage(client, domain, limit=top).accounts
    if accounts and all(e.limit <= 0 for e in accounts):
        return quota_usage(client, domain, limit=top, sort_by="totalUsed").accounts
    return accounts


# --------------------------------------------------------------------------- writes
def _elements(attrs: dict[str, list[str]], allowed: frozenset[str]) -> list[dict[str, str]]:
    """{name: [values]} -> ``a`` elements; ``[]`` removes the attribute."""
    out = []
    for name, values in attrs.items():
        if name not in allowed:
            raise ValueError(tr("Attribute not editable with Diamante: {name}", name=name))
        for v in values or [""]:
            out.append({"n": name, "_content": v})
    return out


def modify_domain(client: SoapClient, domain_id: str, attrs: dict[str, list[str]]) -> None:
    """ModifyDomain: an empty value removes the attribute."""
    if not attrs:
        raise ValueError(tr("Nothing to modify."))
    client.call(
        "ModifyDomainRequest",
        NS_ADMIN,
        {"id": domain_id, "a": _elements(attrs, domain_allowed())},
        idempotent=False,
    )


def modify_cos(client: SoapClient, cos_id: str, attrs: dict[str, list[str]]) -> None:
    """ModifyCos (``id`` is an element there): an empty value removes the attribute."""
    if not attrs:
        raise ValueError(tr("Nothing to modify."))
    client.call(
        "ModifyCosRequest",
        NS_ADMIN,
        {"id": {"_content": cos_id}, "a": _elements(attrs, cos_allowed())},
        idempotent=False,
    )


def validate_domain_name(name: str) -> str:
    """A domain name in lower case (an internationalised one in its ``xn--`` form)."""
    name = name.strip().lower().rstrip(".")
    if len(name) > 253 or not _DOMAIN_NAME.match(name):
        raise ValueError(tr("Invalid domain name: {name!r}", name=name))
    return name


def validate_cos_name(name: str) -> str:
    """Letters, digits, dot, dash and underscore (Diamante's own, careful rule)."""
    name = name.strip()
    if not _COS_NAME.match(name):
        raise ValueError(tr("Invalid class of service name: {name!r}", name=name))
    return name


def create_domain(client: SoapClient, name: str, attrs: dict[str, list[str]]) -> Domain:
    body: dict[str, Any] = {"name": validate_domain_name(name)}
    if attrs:
        body["a"] = _elements(attrs, domain_allowed())
    resp = client.call("CreateDomainRequest", NS_ADMIN, body, idempotent=False)
    nodes = _nodes(resp, "domain")
    return _domain(nodes[0]) if nodes else Domain(body["name"], "")


def delete_domain(client: SoapClient, domain_id: str) -> None:
    client.call("DeleteDomainRequest", NS_ADMIN, {"id": domain_id}, idempotent=False)


def _cos_reply(resp: dict[str, Any], name: str) -> Cos:
    nodes = _nodes(resp, "cos")
    return _cos(nodes[0]) if nodes else Cos(name, "")


def create_cos(client: SoapClient, name: str, attrs: dict[str, list[str]]) -> Cos:
    body: dict[str, Any] = {"name": {"_content": validate_cos_name(name)}}
    if attrs:
        body["a"] = _elements(attrs, cos_allowed())
    return _cos_reply(client.call("CreateCosRequest", NS_ADMIN, body, idempotent=False), name)


def copy_cos(client: SoapClient, source_id: str, name: str) -> Cos:
    """A new class of service with every value of ``source_id``."""
    body = {
        "name": {"_content": validate_cos_name(name)},
        "cos": {"by": "id", "_content": source_id},
    }
    return _cos_reply(client.call("CopyCosRequest", NS_ADMIN, body, idempotent=False), name)


def rename_cos(client: SoapClient, cos_id: str, name: str) -> Cos:
    body = {"id": {"_content": cos_id}, "newName": {"_content": validate_cos_name(name)}}
    return _cos_reply(client.call("RenameCosRequest", NS_ADMIN, body, idempotent=False), name)


def delete_cos(client: SoapClient, cos_id: str) -> None:
    client.call("DeleteCosRequest", NS_ADMIN, {"id": {"_content": cos_id}}, idempotent=False)
