"""`diamante logins ...`: accounts locked out by failed logins, passwords expired or
expiring, accounts never used or inactive, open sessions; ending a user's web sessions
(write action: write mode, confirmation, dry run, audit). Unlocking an account is
``diamante account unlock``."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any

import typer

from diamante.cli.accounts_cmd import (
    DryRunOpt,
    ProfileOpt,
    YesOpt,
    _apply,
    _client,
    _fail,
    _profile,
)
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.logins import api, plans

logins_app = typer.Typer(
    help="Logins and lockouts: locked accounts, expiring passwords, inactive accounts, "
    "sessions (changes need write mode).",
    no_args_is_help=True,
)

DomainOpt = Annotated[str | None, typer.Option("--domain", "-d", help="Only this domain.")]
JsonOpt = Annotated[bool, typer.Option("--json", help="JSON output.")]


def _read[T](profile: str | None, fn: Callable[[SoapClient], T]) -> T:
    prof = _profile(profile)
    try:
        with _client(prof) as client:
            return fn(client)
    except ValueError as exc:
        _fail(str(exc), 2)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    raise AssertionError("unreachable")


def _date(value: datetime | None) -> str:
    return f"{value:%Y-%m-%d %H:%M}" if value else "-"


def _emit(rows: list[dict[str, Any]], columns: tuple[str, ...], as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(rows, indent=2, ensure_ascii=False, default=str))
        return
    if not rows:
        typer.echo(t("logins.cli.none"))
        return
    for row in rows:
        typer.echo(
            "\t".join(str(row.get(c) if row.get(c) not in (None, "") else "-") for c in columns)
        )


@logins_app.command("locked")
def locked(profile: ProfileOpt = None, domain: DomainOpt = None, as_json: JsonOpt = False) -> None:
    """Accounts locked out by failed logins (unlock: diamante account unlock NAME)."""
    found = _read(profile, lambda c: api.collect_locked(c, domain=domain))
    now = datetime.now(UTC)
    rows = [
        {
            "account": a.name,
            "locked_at": _date(a.locked_at),
            "locked_until": _date(a.locked_until) if a.locked_until else "admin unlock",
            "failures": len(a.failures),
            "over": a.lockout_over(now),
        }
        for a in found
    ]
    _emit(rows, ("account", "locked_at", "locked_until", "failures"), as_json)


@logins_app.command("expiring")
def expiring(
    profile: ProfileOpt = None,
    domain: DomainOpt = None,
    days: Annotated[
        int | None, typer.Option("--days", help="Within N days (default: profile).")
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """Passwords already expired or expiring within N days (active accounts)."""
    prof = _profile(profile)
    limit = prof.thresholds.expiry_warn_days if days is None else days
    report = _read(profile, lambda c: api.collect(c, domain=domain))
    now = datetime.now(UTC)
    rows = [
        {"account": a.name, "expires": _date(a.password_expires), "state": "expired"}
        for a in report.expired(now)
    ] + [
        {"account": a.name, "expires": _date(a.password_expires), "state": "expiring"}
        for a in report.expiring(now, limit)
    ]
    _emit(rows, ("account", "expires", "state"), as_json)


@logins_app.command("inactive")
def inactive(
    profile: ProfileOpt = None,
    domain: DomainOpt = None,
    days: Annotated[
        int | None, typer.Option("--days", help="No login for N days (default: profile).")
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """Active accounts never used, or with no login for N days.

    "Never used" counts accounts created over the profile's "never used" days ago; the
    last login is a rough estimate kept by the server."""
    prof = _profile(profile)
    th = prof.thresholds
    limit = th.inactive_days if days is None else days
    report = _read(profile, lambda c: api.collect(c, domain=domain))
    now = datetime.now(UTC)
    rows = [
        {"account": a.name, "last_login": "never", "created": _date(a.created)}
        for a in report.never(now, th.never_used_days)
    ] + [
        {"account": a.name, "last_login": _date(a.last_logon), "created": _date(a.created)}
        for a in report.inactive(now, limit)
    ]
    _emit(rows, ("account", "last_login", "created"), as_json)


@logins_app.command("sessions")
def sessions(
    profile: ProfileOpt = None,
    account: Annotated[str | None, typer.Option("--account", help="Only this account.")] = None,
    kind: Annotated[
        list[str] | None, typer.Option("--type", help="soap, imap, admin (default: all).")
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """Open sessions on the server that answers (GetSessions)."""
    kinds = kind or list(api.SESSION_TYPES)
    bad = [k for k in kinds if k not in api.SESSION_TYPES]
    if bad:
        _fail(t("logins.cli.bad_type", types=", ".join(bad)), 2)
    found = _read(profile, lambda c: api.all_sessions(c, kinds))
    items = found.of(account) if account else found.sessions
    rows = [
        {
            "account": s.account,
            "type": s.kind,
            "session": s.session_id,
            "created": _date(s.created),
            "last_used": _date(s.accessed),
        }
        for s in items
    ]
    _emit(rows, ("account", "type", "created", "last_used"), as_json)
    for k, message in found.errors.items():
        typer.secho(f"{k}: {message}", fg=typer.colors.YELLOW, err=True)


@logins_app.command("end-sessions")
def end_sessions(
    name: str,
    profile: ProfileOpt = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """End every web session of a user (delegated access).

    Not yet verified on a real server; IMAP/POP clients may stay connected."""

    def build(c: SoapClient | None) -> plans.Plan:
        listed: list[api.Session] = []
        if c is not None:
            listed = api.all_sessions(c, ("soap",)).of(name)
        return plans.plan_end_sessions(name, listed)

    _apply(_profile(profile), build, dry_run=dry_run, yes=yes)
