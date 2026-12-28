"""Monitoring checks: evaluate server data against thresholds.

Shared by the CLI (``diamante check ...``, Nagios-style output and exit codes) and by
the GUI dashboard. Summaries are in English on purpose: monitoring tools parse them.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from enum import IntEnum
from typing import Any

import requests

from diamante.core.errors import DiamanteError, PermissionDenied
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.health import api

CHECKS = ("health", "services", "queue", "quota")
DASHBOARD_TOP_QUOTA = 10


class Status(IntEnum):
    OK = 0
    WARNING = 1
    CRITICAL = 2
    UNKNOWN = 3


@dataclass(frozen=True)
class Perf:
    label: str
    value: float
    warn: float | None = None
    crit: float | None = None
    uom: str = ""

    def render(self) -> str:
        def num(v: float | None) -> str:
            if v is None:
                return ""
            return str(int(v)) if float(v).is_integer() else f"{v:.2f}"

        label = self.label if self.label.replace("_", "").isalnum() else f"'{self.label}'"
        return f"{label}={num(self.value)}{self.uom};{num(self.warn)};{num(self.crit)}"


@dataclass
class CheckResult:
    check: str
    status: Status
    summary: str
    perfdata: list[Perf] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def exit_code(self) -> int:
        return int(self.status)

    def line(self) -> str:
        text = f"{self.check.upper()} {self.status.name} - {self.summary}"
        if self.perfdata:
            text += " | " + " ".join(p.render() for p in self.perfdata)
        return text

    def to_json(self) -> str:
        data = asdict(self)
        data["status"] = self.status.name
        data["exit_code"] = self.exit_code
        return json.dumps(redact(data), ensure_ascii=False, default=str)


class ThresholdError(ValueError):
    """Warning threshold greater than critical."""


def _level(value: float, warn: float | None, crit: float | None) -> Status:
    if crit is not None and value >= crit:
        return Status.CRITICAL
    if warn is not None and value >= warn:
        return Status.WARNING
    return Status.OK


def _validate(warn: float | None, crit: float | None) -> None:
    if warn is not None and crit is not None and warn > crit:
        raise ThresholdError(
            tr("warning threshold {warn} is greater than critical {crit}", warn=warn, crit=crit)
        )


def unknown(check: str, message: str) -> CheckResult:
    return CheckResult(check, Status.UNKNOWN, message)


# --------------------------------------------------------------------------- evaluators
def eval_health(client: SoapClient) -> CheckResult:
    healthy = api.check_health(client)
    status = Status.OK if healthy else Status.CRITICAL
    summary = tr("server reports healthy") if healthy else tr("server reports NOT healthy")
    return CheckResult(
        "health", status, summary, [Perf("healthy", int(healthy))], {"healthy": healthy}
    )


def eval_services(
    client: SoapClient, warn: float | None = 1, crit: float | None = 1
) -> CheckResult:
    _validate(warn, crit)
    statuses = api.service_status(client)
    if not statuses:
        return unknown("services", tr("no service status returned (is status collection running?)"))
    down = [s for s in statuses if not s.running]
    status = _level(len(down), warn, crit)
    if down:
        names = ", ".join(f"{s.service}@{s.server}" for s in down[:5])
        more = tr(" (+{count} more)", count=len(down) - 5) if len(down) > 5 else ""
        summary = tr(
            "{count}/{count2} services down: {names}{more}",
            count=len(down),
            count2=len(statuses),
            names=names,
            more=more,
        )
    else:
        summary = tr("all {count} services running", count=len(statuses))
    return CheckResult(
        "services",
        status,
        summary,
        [Perf("down", len(down), warn, crit), Perf("total", len(statuses))],
        {"total": len(statuses), "services": [asdict(s) for s in statuses]},
    )


def eval_queue(client: SoapClient, warn: float | None, crit: float | None) -> CheckResult:
    _validate(warn, crit)
    servers = api.server_names(client, "mta")
    if not servers:
        return unknown("queue", tr("no MTA server found"))
    infos = api.mail_queues_parallel(client, servers)
    ok_infos = [i for i in infos if i.error is None]
    errors = [i for i in infos if i.error is not None]
    status = max((_level(i.total, warn, crit) for i in ok_infos), default=Status.OK)
    if errors and status is Status.OK:
        status = Status.UNKNOWN
    if ok_infos:
        worst = max(ok_infos, key=lambda i: i.total)
        detail = ", ".join(f"{k} {v}" for k, v in sorted(worst.queues.items()) if v)
        summary = tr("max {total} messages on {server}", total=worst.total, server=worst.server) + (
            f" ({detail})" if detail else ""
        )
    else:
        summary = tr("no queue information")
    if errors:
        summary += tr("; {count} server(s) not readable: ", count=len(errors)) + ", ".join(
            e.server for e in errors
        )
    perf = [Perf(i.server, i.total, warn, crit) for i in ok_infos]
    return CheckResult(
        "queue",
        status,
        summary,
        perf,
        {"servers": [{**asdict(i), "total": i.total} for i in infos]},
    )


def eval_quota(
    client: SoapClient, warn: float | None, crit: float | None, *, top: int = 0
) -> CheckResult:
    """Accounts using >= warn % of their quota (all domains, all mailbox servers).

    With ``top`` > 0 (dashboard) the result also lists the ``top`` fullest accounts
    even below the warning threshold.
    """
    _validate(warn, crit)
    domains = api.domain_names(client)
    if not domains:
        return unknown("quota", tr("no domain found"))
    floor = warn if warn is not None else crit if crit is not None else 0.0
    found: list[api.QuotaEntry] = []
    fullest: list[api.QuotaEntry] = []
    errors: list[str] = []
    accounts = 0
    for domain in domains:
        try:
            if top:
                page = api.quota_usage(client, domain, limit=max(top, 1))
                found.extend(e for e in page.accounts if e.limit > 0)
            scan = api.quota_scan(client, domain, floor)
            found.extend(scan.above)
            accounts += scan.total
            if scan.fullest is not None:
                fullest.append(scan.fullest)
        except PermissionDenied:
            raise
        except DiamanteError as exc:
            errors.append(f"{domain}: {redact(str(exc))}")
    unique = {e.name: e for e in found}
    ranked = sorted(unique.values(), key=lambda e: e.percent, reverse=True)
    over_warn = [e for e in ranked if warn is not None and e.percent >= warn]
    over_crit = [e for e in ranked if crit is not None and e.percent >= crit]
    status = Status.CRITICAL if over_crit else Status.WARNING if over_warn else Status.OK
    if errors and status is Status.OK:
        status = Status.UNKNOWN
    max_pct = max((e.percent for e in (*ranked, *fullest)), default=0.0)
    unlimited = not found and not fullest and not errors
    largest = _largest(client, domains, top) if unlimited and top else []
    if over_warn:
        summary = tr(
            "{count} account(s) >= {warn:g}% (max {max_pct:.1f}% {name})",
            count=len(over_warn),
            warn=warn,
            max_pct=max_pct,
            name=ranked[0].name,
        )
    elif unlimited:  # no percentage to show: GetQuotaUsage gives no limit (open point 30)
        summary = tr(
            "no quota limit from GetQuotaUsage in {count} domain(s), {accounts} account(s): "
            "unlimited, or the unified quota of Carbonio 26.06+ (shown in the account, "
            "domain and class of service cards)",
            count=len(domains),
            accounts=accounts,
        )
    else:
        summary = tr(
            "no account above {floor:g}% of quota in {count} domain(s), max {max_pct:.1f}%",
            floor=floor,
            count=len(domains),
            max_pct=max_pct,
        )
    if errors:
        summary += tr("; {count} domain(s) not readable", count=len(errors))
    listed = ranked[: max(top, len(over_warn))] if top else over_warn
    return CheckResult(
        "quota",
        status,
        summary,
        [
            Perf("over_warn", len(over_warn)),
            Perf("over_crit", len(over_crit)),
            Perf("max_pct", round(max_pct, 2), warn, crit, "%"),
        ],
        {
            "domains": len(domains),
            "unlimited": unlimited,
            "errors": errors,
            "accounts": [
                {"name": e.name, "used": e.used, "limit": e.limit, "percent": round(e.percent, 2)}
                for e in listed
            ],
            "largest": [{"name": e.name, "used": e.used} for e in largest],
        },
    )


def _largest(client: SoapClient, domains: list[str], top: int) -> list[api.QuotaEntry]:
    """The ``top`` largest mailboxes by space used (GetQuotaUsage sortBy totalUsed), for
    the dashboard when the server gives no quota limit; a domain that cannot be read is
    left out (its error is already in the quota check)."""
    entries: dict[str, api.QuotaEntry] = {}
    for domain in domains:
        try:
            page = api.quota_usage(client, domain, limit=top, sort_by="totalUsed")
        except DiamanteError:
            continue
        entries.update((e.name, e) for e in page.accounts)
    return sorted(entries.values(), key=lambda e: e.used, reverse=True)[:top]


# --------------------------------------------------------------------------- runners
def thresholds_for(
    check: str, profile: Profile, warn: float | None, crit: float | None
) -> tuple[float | None, float | None]:
    """CLI overrides win; otherwise the profile thresholds (quota, queue) or 1/1 (services)."""
    t = profile.thresholds
    defaults = {
        "quota": (t.quota_warn_pct, t.quota_crit_pct),
        "queue": (float(t.queue_warn), float(t.queue_crit)),
        "services": (1.0, 1.0),
        "health": (None, None),
    }[check]
    return (warn if warn is not None else defaults[0], crit if crit is not None else defaults[1])


def evaluate(
    check: str, client: SoapClient, warn: float | None, crit: float | None, **kw: Any
) -> CheckResult:
    try:
        if check == "health":
            return eval_health(client)
        if check == "services":
            return eval_services(client, warn, crit)
        if check == "queue":
            return eval_queue(client, warn, crit)
        if check == "quota":
            return eval_quota(client, warn, crit, **kw)
        return unknown(check, tr("unknown check '{check}'", check=check))
    except ThresholdError as exc:
        return unknown(check, str(exc))
    except PermissionDenied as exc:
        return unknown(check, tr("insufficient rights: {redact}", redact=redact(str(exc))))
    except DiamanteError as exc:
        return unknown(check, str(redact(str(exc))))


def run_check(
    check: str,
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    warn: float | None = None,
    crit: float | None = None,
    session: requests.Session | None = None,
) -> CheckResult:
    warn, crit = thresholds_for(check, profile, warn, crit)
    if not profile.use_admin:
        return unknown(check, tr("this check needs an admin profile"))
    try:
        with SoapClient(profile, password_provider, session=session) as client:
            return evaluate(check, client, warn, crit)
    except DiamanteError as exc:  # e.g. invalid CA bundle path
        return unknown(check, str(redact(str(exc))))


def run_dashboard(profile: Profile, password_provider: Callable[[], str]) -> dict[str, CheckResult]:
    """All checks with one login, for the GUI.

    The login happens once up front: a wrong password must not be retried four times
    (it could trigger the account lockout policy).
    """
    results: dict[str, CheckResult] = {}
    try:
        with SoapClient(profile, password_provider) as client:
            client.login()
            for check in CHECKS:
                warn, crit = thresholds_for(check, profile, None, None)
                extra = {"top": DASHBOARD_TOP_QUOTA} if check == "quota" else {}
                results[check] = evaluate(check, client, warn, crit, **extra)
    except DiamanteError as exc:
        message = str(redact(str(exc)))
        for check in CHECKS:
            results.setdefault(check, unknown(check, message))
    return results
