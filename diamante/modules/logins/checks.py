"""``diamante check lockouts``: accounts locked out by failed logins.

WARNING/CRITICAL on the number of accounts whose lockout is still running (status
``lockout`` and the lockout duration not over). Summaries in English (parsed by
monitoring tools).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import requests

from diamante.core.errors import DiamanteError, PermissionDenied
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.health.checks import (
    CheckResult,
    Perf,
    ThresholdError,
    _level,
    _validate,
    unknown,
)
from diamante.modules.logins.api import collect_locked


def eval_lockouts(
    client: SoapClient,
    warn: float | None,
    crit: float | None,
    *,
    now: datetime | None = None,
) -> CheckResult:
    _validate(warn, crit)
    now = now or datetime.now(UTC)
    found = collect_locked(client)
    running = [a for a in found if a.locked_out(now)]
    over = len(found) - len(running)
    status = _level(len(running), warn, crit)
    if running:
        names = ", ".join(a.name for a in running[:5])
        more = f" (+{len(running) - 5} more)" if len(running) > 5 else ""
        summary = f"{len(running)} account(s) locked out by failed logins: {names}{more}"
    else:
        summary = "no account locked out by failed logins"
    if over:
        summary += f"; {over} lockout(s) already over"
    return CheckResult(
        "lockouts",
        status,
        summary,
        [Perf("locked", len(running), warn, crit), Perf("lockout_over", over)],
        {
            "accounts": [
                {
                    "name": a.name,
                    "locked_at": a.locked_at.isoformat() if a.locked_at else None,
                    "locked_until": a.locked_until.isoformat() if a.locked_until else None,
                    "over": not a.locked_out(now),
                }
                for a in found
            ]
        },
    )


def run_lockouts_check(
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    warn: float | None = None,
    crit: float | None = None,
    session: requests.Session | None = None,
) -> CheckResult:
    th = profile.thresholds
    warn = float(th.lockout_warn) if warn is None else warn
    crit = float(th.lockout_crit) if crit is None else crit
    if not profile.use_admin:
        return unknown("lockouts", "this check needs an admin profile")
    try:
        with SoapClient(profile, password_provider, session=session) as client:
            return eval_lockouts(client, warn, crit)
    except ThresholdError as exc:
        return unknown("lockouts", str(exc))
    except PermissionDenied as exc:
        return unknown("lockouts", f"insufficient rights: {redact(str(exc))}")
    except DiamanteError as exc:
        return unknown("lockouts", str(redact(str(exc))))
