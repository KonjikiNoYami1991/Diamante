"""Build the audit reports (read-only). Each builder returns a :class:`Report`.

Builders take a logged-in :class:`SoapClient`, the report parameters and a
:class:`RunControl` for progress and cancellation. Per-item failures (one mailbox, one
list) are collected in an "errors" table instead of aborting the whole report;
missing rights on the first call abort with ``PermissionDenied``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from diamante.core.errors import DiamanteError, PermissionDenied
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, first, parse_gentime
from diamante.modules.audit_reports import api
from diamante.modules.audit_reports.model import Column, Report, RunControl, Table
from diamante.modules.health import api as health_api

REPORTS = ("inactive", "grants", "shares", "dl", "quota")
DEFAULT_INACTIVE_DAYS = 90

ERROR_COLUMNS = [
    Column("item", "report.col.item", width=40),
    Column("error", "report.col.error", width=80),
]


def _error_table(errors: list[dict[str, str]]) -> list[Table]:
    return [Table("report.sheet.errors", ERROR_COLUMNS, errors)] if errors else []


def _err(item: str, exc: Exception) -> dict[str, str]:
    return {"item": item, "error": str(redact(str(exc)))}


def _new(report_id: str, client: SoapClient, params: dict[str, Any]) -> Report:
    return Report(
        report_id=report_id,
        title_key=f"report.{report_id}.title",
        profile_name=client.profile.name,
        host=client.profile.host,
        params={k: v for k, v in params.items() if v not in (None, "")},
    )


def _scope_accounts(client: SoapClient, domain: str | None) -> list[api.DirAccount]:
    return list(api.search_accounts(client, domain=domain))


def _forwarding(attrs: dict[str, list[str]]) -> str:
    values = attrs.get("zimbraPrefMailForwardingAddress", []) + attrs.get(
        "zimbraMailForwardingAddress", []
    )
    return ", ".join(dict.fromkeys(v for v in values if v))


# --------------------------------------------------------------------------- inactive
def inactive_accounts(
    client: SoapClient,
    *,
    days: int = DEFAULT_INACTIVE_DAYS,
    domain: str | None = None,
    control: RunControl | None = None,
    now: datetime | None = None,
) -> Report:
    control = control or RunControl()
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(days=days)
    report = _new("inactive", client, {"days": days, "domain": domain})
    report.notes.append("report.inactive.note_estimate")
    total = api.count_accounts(client, domain=domain)
    rows = []
    for i, acc in enumerate(api.search_accounts(client, domain=domain), start=1):
        if i % 50 == 0 or i == 1:
            control.step(i, total, acc.name)
        last = parse_gentime(first(acc.attrs, "zimbraLastLogonTimestamp"))
        if last is not None and last > cutoff:
            continue
        created = parse_gentime(first(acc.attrs, "zimbraCreateTimestamp"))
        rows.append(
            {
                "name": acc.name,
                "display_name": first(acc.attrs, "displayName") or "",
                "status": first(acc.attrs, "zimbraAccountStatus") or "",
                "last_logon": last,
                "days": (now - last).days if last else None,
                "never": last is None,
                "created": created,
                "admin": as_bool(first(acc.attrs, "zimbraIsAdminAccount")),
                "forwarding": _forwarding(acc.attrs),
            }
        )
    rows.sort(key=lambda r: (not r["never"], -(r["days"] or 0), r["name"]))
    report.tables.append(
        Table(
            "report.sheet.inactive",
            [
                Column("name", "report.col.account", width=36),
                Column("display_name", "report.col.display_name", width=28),
                Column("status", "report.col.status", width=12),
                Column("last_logon", "report.col.last_logon", "datetime", 18),
                Column("days", "report.col.days_inactive", "int", 10),
                Column("never", "report.col.never_logged_in", "bool", 10),
                Column("created", "report.col.created", "datetime", 18),
                Column("admin", "report.col.admin", "bool", 8),
                Column("forwarding", "report.col.forwarding", width=36),
            ],
            rows,
        )
    )
    control.step(total, total, "")
    return report


# --------------------------------------------------------------------------- grants
GRANT_COLUMNS = [
    Column("target_type", "report.col.target_type", width=12),
    Column("target_name", "report.col.target", width=36),
    Column("grantee_type", "report.col.grantee_type", width=10),
    Column("grantee_name", "report.col.grantee", width=36),
    Column("right", "report.col.right", width=30),
    Column("deny", "report.col.deny", "bool", 8),
    Column("can_delegate", "report.col.can_delegate", "bool", 10),
]


def grants_report(
    client: SoapClient,
    *,
    domain: str | None = None,
    include_mailboxes: bool = False,
    control: RunControl | None = None,
) -> Report:
    """Administrators, delegated-admin grants, domain grants and (optionally) grants on
    every mailbox (send-as, delegated access...: one request per account)."""
    control = control or RunControl()
    report = _new("grants", client, {"domain": domain, "include_mailboxes": include_mailboxes})
    report.notes.append("report.grants.note_rights")
    admins = list(
        api.search_accounts(
            client,
            domain=domain,
            query="(|(zimbraIsAdminAccount=TRUE)(zimbraIsDelegatedAdminAccount=TRUE))",
        )
    )
    report.tables.append(
        Table(
            "report.sheet.admins",
            [
                Column("name", "report.col.account", width=36),
                Column("display_name", "report.col.display_name", width=28),
                Column("global_admin", "report.col.global_admin", "bool", 12),
                Column("delegated_admin", "report.col.delegated_admin", "bool", 12),
                Column("status", "report.col.status", width=12),
            ],
            [
                {
                    "name": a.name,
                    "display_name": first(a.attrs, "displayName") or "",
                    "global_admin": as_bool(first(a.attrs, "zimbraIsAdminAccount")),
                    "delegated_admin": as_bool(first(a.attrs, "zimbraIsDelegatedAdminAccount")),
                    "status": first(a.attrs, "zimbraAccountStatus") or "",
                }
                for a in admins
            ],
        )
    )

    jobs: list[tuple[str, Callable[[], list[api.Grant]]]] = []
    for a in admins:
        if as_bool(first(a.attrs, "zimbraIsDelegatedAdminAccount")):
            jobs.append((a.name, lambda n=a.name: api.grants_for_grantee(client, n)))
    domains = [domain] if domain else health_api.domain_names(client)
    for d in domains:
        jobs.append((d, lambda d=d: api.grants_on_target(client, "domain", d)))
    if include_mailboxes:
        for acc in _scope_accounts(client, domain):
            jobs.append((acc.name, lambda n=acc.name: api.grants_on_target(client, "account", n)))

    seen: set[tuple] = set()
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for i, (item, job) in enumerate(jobs, start=1):
        control.step(i, len(jobs), item)
        try:
            grants = job()
        except PermissionDenied:
            if i == 1:
                raise
            errors.append({"item": item, "error": tr("permission denied")})
            continue
        except DiamanteError as exc:
            errors.append(_err(item, exc))
            continue
        for g in grants:
            key = (g.target_type, g.target_name, g.grantee_type, g.grantee_name, g.right, g.deny)
            if key not in seen:
                seen.add(key)
                rows.append(g.__dict__.copy())
    rows.sort(key=lambda r: (r["target_type"], r["target_name"], r["grantee_name"], r["right"]))
    report.tables.append(Table("report.sheet.grants", GRANT_COLUMNS, rows))
    report.tables += _error_table(errors)
    return report


# --------------------------------------------------------------------------- shares
def shares_report(
    client: SoapClient, *, domain: str | None = None, control: RunControl | None = None
) -> Report:
    control = control or RunControl()
    report = _new("shares", client, {"domain": domain})
    report.notes.append("report.shares.note_slow")
    accounts = _scope_accounts(client, domain)
    rows, errors = [], []
    for i, acc in enumerate(accounts, start=1):
        control.step(i, len(accounts), acc.name)
        try:
            shares = api.shares_of(client, acc.name)
        except PermissionDenied:
            if i == 1:
                raise
            errors.append({"item": acc.name, "error": tr("permission denied")})
            continue
        except DiamanteError as exc:
            errors.append(_err(acc.name, exc))
            continue
        rows += [s.__dict__.copy() for s in shares]
    report.tables.append(
        Table(
            "report.sheet.shares",
            [
                Column("owner", "report.col.owner", width=32),
                Column("folder_path", "report.col.folder", width=30),
                Column("view", "report.col.view", width=12),
                Column("rights", "report.col.rights", width=10),
                Column("grantee_type", "report.col.grantee_type", width=10),
                Column("grantee_name", "report.col.grantee", width=32),
                Column("grantee_display", "report.col.display_name", width=24),
                Column("mounted", "report.col.mounted", "bool", 10),
            ],
            rows,
        )
    )
    report.tables += _error_table(errors)
    return report


# --------------------------------------------------------------------------- DL
def dl_report(
    client: SoapClient, *, domain: str | None = None, control: RunControl | None = None
) -> Report:
    control = control or RunControl()
    report = _new("dl", client, {"domain": domain})
    lists = api.distribution_lists(client, domain=domain)
    membership: list[dict[str, Any]] = []
    by_member: dict[str, list[str]] = {}
    errors = []
    for i, dl in enumerate(lists, start=1):
        control.step(i, len(lists), dl.name)
        try:
            members = api.dl_members(client, dl.id)
        except PermissionDenied:
            if i == 1:
                raise
            errors.append({"item": dl.name, "error": tr("permission denied")})
            continue
        except DiamanteError as exc:
            errors.append(_err(dl.name, exc))
            continue
        owners = ", ".join(dl.owners)
        if not members:
            membership.append(
                {"list": dl.name, "member": "", "dynamic": dl.dynamic, "owners": owners}
            )
        for m in members:
            membership.append(
                {"list": dl.name, "member": m, "dynamic": dl.dynamic, "owners": owners}
            )
            by_member.setdefault(m, []).append(dl.name)
    report.tables.append(
        Table(
            "report.sheet.dl_members",
            [
                Column("list", "report.col.list", width=36),
                Column("member", "report.col.member", width=36),
                Column("dynamic", "report.col.dynamic", "bool", 10),
                Column("owners", "report.col.owners", width=36),
            ],
            membership,
        )
    )
    report.tables.append(
        Table(
            "report.sheet.dl_by_member",
            [
                Column("member", "report.col.member", width=36),
                Column("count", "report.col.count", "int", 8),
                Column("lists", "report.col.lists", width=80),
            ],
            [
                {"member": m, "count": len(ls), "lists": ", ".join(sorted(ls))}
                for m, ls in sorted(by_member.items())
            ],
        )
    )
    report.tables += _error_table(errors)
    return report


# --------------------------------------------------------------------------- quota
def quota_report(
    client: SoapClient, *, domain: str | None = None, control: RunControl | None = None
) -> Report:
    control = control or RunControl()
    report = _new("quota", client, {"domain": domain})
    domains = [domain] if domain else health_api.domain_names(client)
    rows, errors = [], []
    for i, d in enumerate(domains, start=1):
        control.step(i, len(domains), d)
        offset = 0
        try:
            while True:
                page = health_api.quota_usage(client, d, offset=offset, sort_by="totalUsed")
                rows += [
                    {
                        "name": e.name,
                        "used": e.used,
                        "limit": e.limit,
                        "percent": round(e.percent, 2) if e.limit > 0 else None,
                        "unlimited": e.limit == 0,
                    }
                    for e in page.accounts
                ]
                if not page.more or not page.accounts:
                    break
                offset += len(page.accounts)
                control.step(i, len(domains), d)
        except PermissionDenied:
            if i == 1:
                raise
            errors.append({"item": d, "error": tr("permission denied")})
        except DiamanteError as exc:
            errors.append(_err(d, exc))
    rows.sort(key=lambda r: (-(r["percent"] or -1), -r["used"], r["name"]))
    report.tables.append(
        Table(
            "report.sheet.quota",
            [
                Column("name", "report.col.account", width=36),
                Column("used", "report.col.used", "bytes", 12),
                Column("limit", "report.col.limit", "bytes", 12),
                Column("percent", "report.col.percent", "percent", 10),
                Column("unlimited", "report.col.unlimited", "bool", 10),
            ],
            rows,
        )
    )
    report.tables += _error_table(errors)
    return report


BUILDERS: dict[str, Callable[..., Report]] = {
    "inactive": inactive_accounts,
    "grants": grants_report,
    "shares": shares_report,
    "dl": dl_report,
    "quota": quota_report,
}


# Parameters each report accepts (besides ``control``); others are ignored.
REPORT_PARAMS: dict[str, tuple[str, ...]] = {
    "inactive": ("days", "domain"),
    "grants": ("domain", "include_mailboxes"),
    "shares": ("domain",),
    "dl": ("domain",),
    "quota": ("domain",),
}


def build(
    report_id: str, client: SoapClient, *, control: RunControl | None = None, **params: Any
) -> Report:
    if report_id not in BUILDERS:
        raise ValueError(tr("Unknown report: {report_id}", report_id=report_id))
    accepted = {k: v for k, v in params.items() if k in REPORT_PARAMS[report_id] and v is not None}
    return BUILDERS[report_id](client, control=control, **accepted)


def run_report(
    report_id: str,
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    control: RunControl | None = None,
    **params: Any,
) -> Report:
    """Log in once (a wrong password is never retried) and build the report."""
    with SoapClient(profile, password_provider) as client:
        client.login()
        return build(report_id, client, control=control, **params)


def all_report_ids() -> Iterable[str]:
    return REPORTS
