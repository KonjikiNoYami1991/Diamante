"""`diamante history ...`: record health measures locally and read their trends.

``record`` reads the server (read-only) and appends to the local history; schedule it
(Windows Task Scheduler, cron) to build the trends. ``show`` and ``forecast`` only read
the local file. Exit codes: 0 ok, 1 ``record`` partly failed, 2 error.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated

import typer

from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.core.tls import TlsMode
from diamante.modules.history.forecast import forecast_all
from diamante.modules.history.recorder import PARTS, record
from diamante.modules.history.store import METRICS, HistoryStore
from diamante.modules.history.units import human_bytes, human_count

history_app = typer.Typer(
    help="Health measures recorded locally over time, trends and quota forecast.",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
DaysOpt = Annotated[int, typer.Option("--days", min=1, max=3660, help="How far back.")]
JsonOpt = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]


def _fail(message: str, code: int = 2) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def _profile(name: str | None) -> Profile:
    if not name:
        _fail(t("cli.missing_profile"))
    try:
        return ProfileStore().get(name)
    except ConfigError as exc:
        _fail(str(exc))
    raise AssertionError("unreachable")


@history_app.command("record")
def history_record(
    profile: ProfileOpt = None,
    part: Annotated[
        list[str] | None,
        typer.Option("--part", help="services, queue, quota (repeatable; default all)."),
    ] = None,
    quiet: Annotated[bool, typer.Option("--quiet", "-q", help="Print nothing if all ok.")] = False,
) -> None:
    """Read services, queues and quotas once and add them to the local history."""
    prof = _profile(profile)
    parts = tuple(dict.fromkeys(p.strip().lower() for p in part or [] if p.strip())) or PARTS
    if prof.tls_mode is TlsMode.INSECURE and not quiet:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    try:
        result = record(prof, lambda: secrets.require_password(prof.id), parts=parts)
    except ValueError as exc:
        _fail(str(exc))
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    for error in result.errors:
        typer.secho(t("hist.partial", detail=error), fg=typer.colors.YELLOW, err=True)
    if not quiet or result.errors:
        typer.echo(t("hist.recorded", rows=result.rows, accounts=result.accounts))
    raise typer.Exit(1 if result.errors else 0)


@history_app.command("show")
def history_show(
    metric: Annotated[str, typer.Argument(help=", ".join(METRICS))],
    subject: Annotated[
        str, typer.Argument(help="Server (queue), server/queue, or account (quota_*).")
    ] = "",
    profile: ProfileOpt = None,
    days: DaysOpt = 30,
    json_out: JsonOpt = False,
) -> None:
    """The recorded values of one measure (list the subjects when none is given)."""
    prof = _profile(profile)
    if metric not in METRICS:
        _fail(t("hist.bad_metric", metric=metric, valid=", ".join(METRICS)))
    store = HistoryStore(prof)
    if metric in ("queue", "quota_used", "quota_limit") and not subject:
        subjects = store.subjects(metric)
        if json_out:
            typer.echo(json.dumps(subjects, ensure_ascii=False))
        else:
            for s in subjects:
                typer.echo(s)
            if not subjects:
                typer.echo(t("hist.empty"))
        return
    points = store.series(metric, subject.lower(), since=datetime.now(UTC) - timedelta(days=days))
    fmt = human_bytes if metric.startswith("quota") else human_count
    if json_out:
        typer.echo(json.dumps([{"ts": p.ts.isoformat(), "value": p.value} for p in points]))
        return
    if not points:
        typer.echo(t("hist.empty"))
        return
    for p in points:
        typer.echo(f"{p.ts.astimezone():%Y-%m-%d %H:%M}\t{fmt(p.value)}")
    values = [p.value for p in points]
    typer.echo(
        t(
            "hist.summary",
            count=len(values),
            low=fmt(min(values)),
            high=fmt(max(values)),
            last=fmt(values[-1]),
        )
    )


@history_app.command("forecast")
def history_forecast(
    profile: ProfileOpt = None,
    days: Annotated[
        int, typer.Option("--days", min=3, max=3660, help="Readings used (window).")
    ] = 30,
    within: Annotated[
        int | None, typer.Option("--within", min=0, help="Only mailboxes full within N days.")
    ] = None,
    limit: Annotated[int, typer.Option("--limit", min=1)] = 20,
    json_out: JsonOpt = False,
) -> None:
    """When each mailbox will reach its quota, soonest first (an estimate)."""
    prof = _profile(profile)
    found = forecast_all(HistoryStore(prof), window_days=days)
    if within is not None:
        found = [f for f in found if f.days_left is not None and f.days_left <= within]
    found = found[:limit]
    if json_out:
        typer.echo(
            json.dumps(
                [
                    {
                        "account": f.account,
                        "used": f.used,
                        "limit": f.limit,
                        "percent": round(f.percent, 2),
                        "per_day": round(f.per_day, 1),
                        "days_left": None if f.days_left is None else round(f.days_left, 1),
                        "full_on": f.full_on.isoformat() if f.full_on else None,
                        "points": f.points,
                    }
                    for f in found
                ],
                indent=2,
            )
        )
        return
    if not found:
        typer.echo(t("hist.empty_quota"))
        return
    for f in found:
        when = (
            t("hist.full_in", days=f"{f.days_left:.0f}", date=f"{f.full_on.astimezone():%Y-%m-%d}")
            if f.days_left is not None and f.full_on
            else t("hist.no_date")
        )
        typer.echo(
            f"{f.account}\t{human_bytes(f.used)} / {human_bytes(f.limit)} ({f.percent:.1f}%)"
            f"\t{when}"
        )


@history_app.command("prune")
def history_prune(
    profile: ProfileOpt = None,
    days: Annotated[
        int | None, typer.Option("--days", min=1, help="Keep this many days (default: profile).")
    ] = None,
) -> None:
    """Delete local readings older than the retention (nothing changes on the server)."""
    prof = _profile(profile)
    removed = HistoryStore(prof).prune(days or prof.history_days)
    typer.echo(t("hist.pruned", count=removed))


@history_app.command("info")
def history_info(profile: ProfileOpt = None) -> None:
    """Where the history is stored, how many readings, when it was last recorded."""
    prof = _profile(profile)
    store = HistoryStore(prof)
    typer.echo(str(store.path))
    last = store.last_recorded()
    typer.echo(
        t("hist.last", when=f"{last.astimezone():%Y-%m-%d %H:%M}") if last else t("hist.never")
    )
    for metric, count in sorted(store.stats().items()):
        typer.echo(f"{metric}: {count}")
    typer.echo(t("hist.retention", days=prof.history_days))
