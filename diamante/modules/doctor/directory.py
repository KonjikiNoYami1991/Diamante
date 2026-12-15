"""Doctor: consistency of the directory (read-only).

Requests verified on the Carbonio SOAP API reference (urn:zimbraAdmin, v4.36.3):
``GetAllDomains``, ``SearchDirectory`` (accounts with ``applyCos=1`` so values inherited
from the class of service are returned; lists and resources for their addresses),
``GetAllDistributionLists`` (owners), ``GetDistributionList`` (members), ``GetGrants``
and ``GetShareInfo``.

Attributes from the official "Carbonio Directory Attributes" table:
``zimbraMailForwardingAddress`` (admin forwarding), ``zimbraPrefMailForwardingAddress``
(user forwarding), ``zimbraPrefMailLocalDeliveryDisabled``,
``zimbraPrefOutOfOfficeReplyEnabled`` / ``FromDate`` / ``UntilDate`` (gentime),
``zimbraPasswordMaxAge`` (days, 0 = never, inherited from the COS),
``zimbraPasswordModifiedTime`` (gentime), ``zimbraLastLogonTimestamp``,
``zimbraCreateTimestamp``, ``zimbraAccountStatus``, ``zimbraIsAdminAccount``,
``zimbraIsDelegatedAdminAccount``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from diamante.core.profiles import Thresholds
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_int, first, parse_gentime
from diamante.modules.audit_reports.api import (
    distribution_lists,
    dl_members,
    grants_for_grantee,
    grants_on_target,
    search_accounts,
    shares_of,
)
from diamante.modules.doctor.model import Finding, Severity
from diamante.modules.finder.api import search_directory
from diamante.modules.health.api import domain_names

ACCOUNT_ATTRS = (
    "mail",
    "zimbraMailAlias",
    "zimbraAccountStatus",
    "zimbraMailForwardingAddress",
    "zimbraPrefMailForwardingAddress",
    "zimbraPrefMailLocalDeliveryDisabled",
    "zimbraPrefOutOfOfficeReplyEnabled",
    "zimbraPrefOutOfOfficeFromDate",
    "zimbraPrefOutOfOfficeUntilDate",
    "zimbraPasswordMaxAge",
    "zimbraPasswordModifiedTime",
    "zimbraLastLogonTimestamp",
    "zimbraCreateTimestamp",
    "zimbraIsAdminAccount",
    "zimbraIsDelegatedAdminAccount",
)
CLOSED = ("closed", "locked", "lockout")
MAX_LISTS = 5000
MAX_CLOSED = 200

Progress = Callable[[str], None]


@dataclass(frozen=True)
class AccountInfo:
    name: str
    status: str
    addresses: frozenset[str]
    forwards: tuple[str, ...]
    no_local_copy: bool
    autoreply: bool
    autoreply_from: datetime | None
    autoreply_until: datetime | None
    password_max_age: int
    password_changed: datetime | None
    last_logon: datetime | None
    created: datetime | None
    admin: bool


@dataclass(frozen=True)
class ListInfo:
    name: str
    id: str
    dynamic: bool
    owners: tuple[str, ...]
    members: tuple[str, ...]


@dataclass
class Directory:
    domains: set[str]
    accounts: list[AccountInfo]
    lists: list[ListInfo]
    other_addresses: set[str]  # addresses of lists and resources
    truncated_lists: bool = False

    def owner_map(self) -> dict[str, AccountInfo]:
        return {address: a for a in self.accounts for address in a.addresses}


def _domain(address: str) -> str:
    return address.rsplit("@", 1)[-1].lower() if "@" in address else ""


def collect(client: SoapClient, *, progress: Progress | None = None) -> Directory:
    """Read what the directory checks need (a few paged searches, one call per list)."""
    step = progress or (lambda _s: None)
    step("domains")
    domains = {d.lower() for d in domain_names(client, scoped=False)}  # internal ones
    step("accounts")
    accounts = []
    for acc in search_accounts(client, attrs=ACCOUNT_ATTRS, apply_cos=True):
        attrs = acc.attrs
        addresses = {acc.name.lower()}
        for attr in ("mail", "zimbraMailAlias"):
            addresses.update(v.lower() for v in attrs.get(attr, []) if v)
        forwards = []
        for attr in ("zimbraMailForwardingAddress", "zimbraPrefMailForwardingAddress"):
            for value in attrs.get(attr, []):
                # the user preference may hold several addresses separated by commas
                forwards += [v.strip().lower() for v in value.split(",") if v.strip()]
        accounts.append(
            AccountInfo(
                name=acc.name,
                status=(first(attrs, "zimbraAccountStatus") or "active").lower(),
                addresses=frozenset(addresses),
                forwards=tuple(dict.fromkeys(forwards)),
                no_local_copy=as_bool(first(attrs, "zimbraPrefMailLocalDeliveryDisabled")),
                autoreply=as_bool(first(attrs, "zimbraPrefOutOfOfficeReplyEnabled")),
                autoreply_from=parse_gentime(first(attrs, "zimbraPrefOutOfOfficeFromDate")),
                autoreply_until=parse_gentime(first(attrs, "zimbraPrefOutOfOfficeUntilDate")),
                password_max_age=as_int(first(attrs, "zimbraPasswordMaxAge")),
                password_changed=parse_gentime(first(attrs, "zimbraPasswordModifiedTime")),
                last_logon=parse_gentime(first(attrs, "zimbraLastLogonTimestamp")),
                created=parse_gentime(first(attrs, "zimbraCreateTimestamp")),
                admin=as_bool(first(attrs, "zimbraIsAdminAccount"))
                or as_bool(first(attrs, "zimbraIsDelegatedAdminAccount")),
            )
        )
    step("lists")
    other: set[str] = set()
    for entry in search_directory(client, "", kinds=("dl", "resource"), max_results=100_000):
        other.update(entry.addresses)
    lists, truncated = [], False
    all_lists = distribution_lists(client)
    for i, dl in enumerate(all_lists):
        if i >= MAX_LISTS:
            truncated = True
            break
        step(dl.name)
        members = () if dl.dynamic else tuple(dl_members(client, dl.id))
        lists.append(ListInfo(dl.name, dl.id, dl.dynamic, tuple(dl.owners), members))
    return Directory(domains, accounts, lists, other, truncated)


# --------------------------------------------------------------------------- checks
def _forward_findings(d: Directory) -> list[Finding]:
    out: list[Finding] = []
    owners = d.owner_map()
    for acc in d.accounts:
        external = [f for f in acc.forwards if _domain(f) not in d.domains]
        if external:
            key = "doc.f.forward_external_nocopy" if acc.no_local_copy else "doc.f.forward_external"
            out.append(
                Finding(
                    "forward_external",
                    Severity.WARNING,
                    acc.name,
                    key,
                    {"to": ", ".join(external)},
                )
            )
        unknown = [
            f
            for f in acc.forwards
            if _domain(f) in d.domains and f not in owners and f not in d.other_addresses
        ]
        if unknown:
            out.append(
                Finding(
                    "forward_unknown",
                    Severity.WARNING,
                    acc.name,
                    "doc.f.forward_unknown",
                    {"to": ", ".join(unknown)},
                )
            )
    # loops: account -> account through local forwarding addresses
    edges = {
        acc.name.lower(): sorted(
            {owners[f].name.lower() for f in acc.forwards if f in owners} - {acc.name.lower()}
        )
        for acc in d.accounts
    }
    seen: set[tuple[str, ...]] = set()

    def visit(node: str, path: list[str]) -> None:
        for nxt in edges.get(node, []):
            if nxt in path:
                cycle = path[path.index(nxt) :]
                start = cycle.index(min(cycle))
                key = tuple(cycle[start:] + cycle[:start])
                if key not in seen:
                    seen.add(key)
                    out.append(
                        Finding(
                            "forward_loop",
                            Severity.CRITICAL,
                            key[0],
                            "doc.f.forward_loop",
                            {"chain": " → ".join((*key, key[0]))},
                        )
                    )
            elif len(path) < 20:
                visit(nxt, [*path, nxt])

    for node in sorted(edges):
        visit(node, [node])
    return out


def _list_findings(d: Directory) -> list[Finding]:
    out: list[Finding] = []
    owners = d.owner_map()
    for dl in d.lists:
        if not dl.dynamic and not dl.members:
            out.append(Finding("list_empty", Severity.WARNING, dl.name, "doc.f.list_empty"))
        if not dl.owners:
            out.append(Finding("list_no_owner", Severity.INFO, dl.name, "doc.f.list_no_owner"))
        locked = [
            f"{m} ({owners[m.lower()].status})"
            for m in dl.members
            if m.lower() in owners and owners[m.lower()].status in CLOSED
        ]
        if locked:
            out.append(
                Finding(
                    "locked_in_list",
                    Severity.WARNING,
                    dl.name,
                    "doc.f.locked_in_list",
                    {"members": ", ".join(locked)},
                )
            )
    return out


def _days(delta: timedelta) -> int:
    return int(delta.total_seconds() // 86400)


def _date(value: datetime) -> str:
    return value.astimezone().strftime("%Y-%m-%d")


def _account_findings(d: Directory, th: Thresholds, now: datetime) -> list[Finding]:
    out: list[Finding] = []
    for acc in d.accounts:
        active = acc.status == "active"
        if acc.autoreply and active and (acc.autoreply_until is None or acc.autoreply_until > now):
            since = acc.autoreply_from
            if since is None:
                out.append(
                    Finding("autoreply_long", Severity.INFO, acc.name, "doc.f.autoreply_nodate")
                )
            elif _days(now - since) >= th.autoreply_days:
                out.append(
                    Finding(
                        "autoreply_long",
                        Severity.WARNING,
                        acc.name,
                        "doc.f.autoreply_long",
                        {"since": _date(since), "days": _days(now - since)},
                    )
                )
        if (
            active
            and acc.last_logon is None
            and acc.created is not None
            and _days(now - acc.created) >= th.never_used_days
        ):
            out.append(
                Finding(
                    "never_used",
                    Severity.INFO,
                    acc.name,
                    "doc.f.never_used",
                    {"created": _date(acc.created), "days": _days(now - acc.created)},
                )
            )
        if active and acc.password_max_age > 0 and acc.password_changed is not None:
            expires = acc.password_changed + timedelta(days=acc.password_max_age)
            left = _days(expires - now)
            if expires <= now:
                out.append(
                    Finding(
                        "password_expired",
                        Severity.WARNING,
                        acc.name,
                        "doc.f.password_expired",
                        {"date": _date(expires)},
                    )
                )
            elif left <= th.expiry_warn_days:
                out.append(
                    Finding(
                        "password_expiring",
                        Severity.INFO,
                        acc.name,
                        "doc.f.password_expiring",
                        {"date": _date(expires), "days": left},
                    )
                )
        if acc.admin and active:
            if acc.last_logon is None:
                out.append(
                    Finding("admin_inactive", Severity.WARNING, acc.name, "doc.f.admin_never")
                )
            elif _days(now - acc.last_logon) >= th.admin_inactive_days:
                out.append(
                    Finding(
                        "admin_inactive",
                        Severity.WARNING,
                        acc.name,
                        "doc.f.admin_inactive",
                        {"last": _date(acc.last_logon), "days": _days(now - acc.last_logon)},
                    )
                )
    return out


def directory_findings(
    d: Directory, thresholds: Thresholds, *, now: datetime | None = None
) -> list[Finding]:
    now = now or datetime.now(UTC)
    return _forward_findings(d) + _list_findings(d) + _account_findings(d, thresholds, now)


def access_findings(
    client: SoapClient, d: Directory, *, progress: Progress | None = None
) -> tuple[list[Finding], bool]:
    """Grants and shares still given to, or on, closed / locked accounts.

    Returns the findings and whether the cap of accounts read was reached.
    """
    closed = [a for a in d.accounts if a.status in CLOSED]
    out: list[Finding] = []
    for acc in closed[:MAX_CLOSED]:
        if progress:
            progress(acc.name)
        held = [g for g in grants_for_grantee(client, acc.name) if not g.deny]
        if held:
            rights = sorted({f"{g.right} → {g.target_name or g.target_type}" for g in held})
            out.append(
                Finding(
                    "grants_closed",
                    Severity.WARNING,
                    acc.name,
                    "doc.f.grants_held",
                    {"status": acc.status, "rights": ", ".join(rights)},
                )
            )
        given = [g for g in grants_on_target(client, "account", acc.name) if not g.deny]
        if given:
            who = sorted({f"{g.grantee_name or g.grantee_type} ({g.right})" for g in given})
            out.append(
                Finding(
                    "grants_closed",
                    Severity.WARNING,
                    acc.name,
                    "doc.f.grants_on",
                    {"status": acc.status, "who": ", ".join(who)},
                )
            )
        shares = shares_of(client, acc.name)
        if shares:
            folders = sorted(
                {f"{s.folder_path} → {s.grantee_name or s.grantee_type}" for s in shares}
            )
            out.append(
                Finding(
                    "shares_closed",
                    Severity.INFO,
                    acc.name,
                    "doc.f.shares_closed",
                    {"status": acc.status, "shares": ", ".join(folders)},
                )
            )
    return out, len(closed) > MAX_CLOSED
