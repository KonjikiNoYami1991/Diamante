"""``diamante check forecast``: mailboxes estimated full within N days (local history).

The check reads the local history only (optionally recording first), so it is quick and
puts no load on the server. Stale history (not recorded for ``STALE_DAYS``) is UNKNOWN.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from diamante.core.errors import DiamanteError
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.modules.health.checks import CheckResult, Perf, Status, unknown
from diamante.modules.history.forecast import forecast_all
from diamante.modules.history.recorder import record
from diamante.modules.history.store import HistoryStore

STALE_DAYS = 2


def eval_forecast(
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    warn: float | None = None,
    crit: float | None = None,
    record_first: bool = False,
    store: HistoryStore | None = None,
    now: datetime | None = None,
    **record_kw: object,
) -> CheckResult:
    th = profile.thresholds
    warn = th.forecast_warn_days if warn is None else warn
    crit = th.forecast_crit_days if crit is None else crit
    if crit > warn:
        return unknown(
            "forecast",
            tr("critical ({crit:g} days) must be <= warning ({warn:g} days)", crit=crit, warn=warn),
        )
    store = store or HistoryStore(profile)
    if record_first:
        try:
            result = record(profile, password_provider, store=store, now=now, **record_kw)  # type: ignore[arg-type]
        except (DiamanteError, ValueError) as exc:
            return unknown("forecast", tr("recording failed: {redact}", redact=redact(str(exc))))
        if result.errors:
            return unknown("forecast", tr("recording failed: ") + "; ".join(result.errors))
    now = now or datetime.now(UTC)
    last = store.last_recorded()
    if last is None:
        return unknown("forecast", tr("no history recorded yet (diamante history record)"))
    if now - last > timedelta(days=STALE_DAYS):
        return unknown(
            "forecast", tr("history not recorded since {last:%Y-%m-%d %H:%M} UTC", last=last)
        )
    found = [f for f in forecast_all(store, now=now) if f.days_left is not None]
    over_crit = [f for f in found if f.days_left is not None and f.days_left <= crit]
    over_warn = [f for f in found if f.days_left is not None and f.days_left <= warn]
    status = Status.CRITICAL if over_crit else Status.WARNING if over_warn else Status.OK
    soonest = found[0] if found else None
    if over_warn:
        names = ", ".join(f"{f.account} ({f.days_left:.0f}d)" for f in over_warn[:5])
        more = tr(" (+{count} more)", count=len(over_warn) - 5) if len(over_warn) > 5 else ""
        summary = tr(
            "{count} mailbox(es) full within {warn:g} days: {names}{more}",
            count=len(over_warn),
            warn=warn,
            names=names,
            more=more,
        )
    elif soonest is not None and soonest.days_left is not None:
        summary = tr(
            "no mailbox full within {warn:g} days (soonest {account} in {days_left:.0f} days)",
            warn=warn,
            account=soonest.account,
            days_left=soonest.days_left,
        )
    else:
        summary = tr("no growing mailbox")
    days = soonest.days_left if soonest is not None and soonest.days_left is not None else -1
    return CheckResult(
        "forecast",
        status,
        summary,
        [
            Perf("over_warn", len(over_warn)),
            Perf("over_crit", len(over_crit)),
            Perf("soonest_days", round(days, 1), warn, crit),
        ],
        {
            "accounts": [
                {
                    "account": f.account,
                    "days_left": round(f.days_left or 0, 1),
                    "percent": round(f.percent, 2),
                }
                for f in over_warn
            ]
        },
    )
