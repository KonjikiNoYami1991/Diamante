"""``diamante check domain-limits``: domains near their maximum number of accounts.

WARNING/CRITICAL on the highest use (percent) of an account limit: the domain limit
(``zimbraDomainMaxAccounts``) or a class of service limit in a domain
(``zimbraDomainCOSMaxAccounts``). OK when no domain has a limit. Summaries in English
(parsed by monitoring tools).
"""

from __future__ import annotations

from collections.abc import Callable

import requests

from diamante.core.errors import DiamanteError, PermissionDenied
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.domains.api import Limit, overview
from diamante.modules.health.checks import (
    CheckResult,
    Perf,
    Status,
    ThresholdError,
    _level,
    _validate,
    unknown,
)

CHECK = "domain-limits"


def _shown(limit: Limit) -> str:
    """``example.org [pro, 25 GB] 3/1 (2 over)``: seats by mailbox size, plain English
    for monitoring tools."""
    label = limit.domain
    if limit.cos_id:
        size = ""
        if limit.size == 0:
            size = ", unlimited"
        elif limit.size:
            size = f", {limit.size / 1024**3:g} GB"
        label = f"{limit.domain} [{limit.cos_name}{size}]"
    over = f" ({limit.over} over)" if limit.over else ""
    return f"{label} {limit.used}/{limit.max}{over}"


def eval_domain_limits(client: SoapClient, warn: float | None, crit: float | None) -> CheckResult:
    _validate(warn, crit)
    view = overview(client)
    limits = sorted(view.limits(), key=lambda x: x.percent, reverse=True)
    errors = sorted(c.domain for c in view.counts.values() if c.error)
    details = {
        "limits": [
            {
                "domain": x.domain,
                "cos": x.cos_name or None,
                "used": x.used,
                "max": x.max,
                "free": x.free,
                "over": x.over,
                "size": x.size,
                "percent": round(x.percent, 1),
            }
            for x in limits
        ],
        "not_counted": errors,
    }
    if not limits:
        summary = tr("no domain has an account limit")
        if errors:
            summary += tr("; accounts not counted in {errors}", errors=", ".join(errors))
        limited = {d.name for d in view.domains if d.max_accounts or d.cos_max}
        failed = limited & set(errors) or (errors and not view.counts.keys() - set(errors))
        status = Status.UNKNOWN if failed else Status.OK
        return CheckResult(CHECK, status, summary, [Perf("limits", 0)], details)
    top = limits[0]
    status = _level(top.percent, warn, crit)
    over = [x for x in limits if _level(x.percent, warn, crit) is not Status.OK]
    if over:
        shown = ", ".join(_shown(x) for x in over[:5])
        more = tr(" (+{count} more)", count=len(over) - 5) if len(over) > 5 else ""
        summary = tr(
            "{count} account limit(s) near full: {shown}{more}",
            count=len(over),
            shown=shown,
            more=more,
        )
    else:
        summary = tr(
            "{count} account limit(s) OK; fullest {shown}", count=len(limits), shown=_shown(top)
        )
    if errors:
        summary += tr("; accounts not counted in {errors}", errors=", ".join(errors))
        limited = {d.name for d in view.domains if d.max_accounts or d.cos_max}
        if status is Status.OK and limited & set(errors):
            status = Status.UNKNOWN
    perf = [Perf("fullest_pct", round(top.percent, 1), warn, crit), Perf("limits", len(limits))]
    return CheckResult(CHECK, status, summary, perf, details)


def run_domain_limits_check(
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    warn: float | None = None,
    crit: float | None = None,
    session: requests.Session | None = None,
) -> CheckResult:
    th = profile.thresholds
    warn = float(th.domain_limit_warn_pct) if warn is None else warn
    crit = float(th.domain_limit_crit_pct) if crit is None else crit
    if not profile.use_admin:
        return unknown(CHECK, tr("this check needs an admin profile"))
    try:
        with SoapClient(profile, password_provider, session=session) as client:
            return eval_domain_limits(client, warn, crit)
    except ThresholdError as exc:
        return unknown(CHECK, str(exc))
    except PermissionDenied as exc:
        return unknown(CHECK, tr("insufficient rights: {redact}", redact=redact(str(exc))))
    except DiamanteError as exc:
        return unknown(CHECK, str(redact(str(exc))))
