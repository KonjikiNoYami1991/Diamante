"""`diamante calendar ...`: free/busy of several people and their common free slots.

Read-only. Exit codes: 0 at least one common free slot, 1 none, 2 usage or connection
error.
"""

from __future__ import annotations

import json
from datetime import date, time
from typing import Annotated

import typer

from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import ProfileStore
from diamante.core.redact import redact
from diamante.core.tls import TlsMode
from diamante.modules.calendar.freebusy import Window, common_free, render_text, timeline
from diamante.modules.calendar.session import read_freebusy

calendar_app = typer.Typer(
    help="Calendars: free/busy and common free slots (read-only).", no_args_is_help=True
)


def _fail(message: str, code: int = 2) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def _time(value: str, what: str) -> time:
    try:
        return time.fromisoformat(value)
    except ValueError:
        _fail(t("cal.bad_time", what=what, value=value))
    raise AssertionError("unreachable")


def _date(value: str | None) -> date:
    if not value:
        return date.today()
    try:
        return date.fromisoformat(value)
    except ValueError:
        _fail(t("cal.bad_date", what="--from", value=value))
    raise AssertionError("unreachable")


def day_label(day: date) -> str:
    return f"{t(f'cal.weekday.{day.weekday()}')} {day.isoformat()}"


@calendar_app.command("freebusy")
def freebusy(
    people: Annotated[list[str], typer.Argument(help="E-mail addresses.")],
    profile: Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")] = None,
    first: Annotated[
        str | None, typer.Option("--from", help="First day (YYYY-MM-DD); default today.")
    ] = None,
    days: Annotated[int, typer.Option("--days", help="Number of days (1-62).")] = 5,
    day_start: Annotated[str, typer.Option("--start", help="Working day start.")] = "09:00",
    day_end: Annotated[str, typer.Option("--end", help="Working day end.")] = "18:00",
    step: Annotated[int, typer.Option("--step", help="Grid step: 15, 30 or 60 minutes.")] = 30,
    minimum: Annotated[int, typer.Option("--min", help="Shortest free slot, minutes.")] = 30,
    weekends: Annotated[bool, typer.Option("--weekends", help="Include Sat and Sun.")] = False,
    tentative_free: Annotated[
        bool, typer.Option("--tentative-free", help="Count tentative events as free.")
    ] = False,
    json_out: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Free/busy grid of several people and the slots in which all of them are free."""
    if not profile:
        _fail(t("cli.missing_profile"))
    try:
        prof = ProfileStore().get(profile)
    except ConfigError as exc:
        _fail(str(exc))
    try:
        window = Window(
            _date(first),
            days,
            _time(day_start, "--start"),
            _time(day_end, "--end"),
            skip_weekends=not weekends,
            step_minutes=step,
        )
    except ValueError as exc:
        _fail(str(exc))
    if prof.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    try:
        slots = read_freebusy(prof, lambda: secrets.require_password(prof.id), people, window)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    except ValueError as exc:
        _fail(str(exc))
    free = common_free(slots, window, min_minutes=minimum, tentative_is_busy=not tentative_free)
    if json_out:
        data = {
            "people": list(slots),
            "step_minutes": window.step_minutes,
            "days": {d.isoformat(): rows for d, rows in timeline(slots, window).items()},
            "common_free": [{"start": s.isoformat(), "end": e.isoformat()} for s, e in free],
        }
        typer.echo(json.dumps(data, indent=2))
    else:
        labels = {d.isoformat(): day_label(d) for d in window.dates()}
        for line in render_text(slots, window, labels):
            typer.echo(line)
        typer.echo(t("cal.legend"))
        typer.echo("")
        typer.secho(t("cal.common_free", count=len(free)), bold=True)
        for s, e in free:
            typer.echo(f"  {day_label(s.date())}  {s:%H:%M} - {e:%H:%M}")
    raise typer.Exit(0 if free else 1)
