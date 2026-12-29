"""`diamante compare ...`: put accounts, classes of service or lists side by side.

Read-only. Exit codes: 0 no differences, 1 differences found, 2 usage or connection error
(like ``diff``), so a comparison can be used in scripts.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.core.tls import TlsMode
from diamante.core.writes import WriteModeDisabled, require_write_mode
from diamante.modules.audit_reports.writers import FORMATS, write
from diamante.modules.compare import words
from diamante.modules.compare.diff import Comparison, display_key, display_values
from diamante.modules.compare.export import section_title, status_text, to_report
from diamante.modules.compare.sources import (
    DELEGATED_KINDS,
    Options,
    Target,
    events_access_change,
    run_comparison,
)

compare_app = typer.Typer(
    help="Compare accounts, classes of service or distribution lists (read-only).",
    no_args_is_help=True,
)

NamesArg = Annotated[
    list[str], typer.Argument(help="Two or more names (one with --other-profile).")
]
ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
OtherOpt = Annotated[
    str | None,
    typer.Option(
        "--other-profile",
        help="Read the last object from this profile: one name = the same object on both.",
    ),
]
AllOpt = Annotated[bool, typer.Option("--all", help="Also list what is the same.")]
HiddenOpt = Annotated[
    bool, typer.Option("--show-hidden", help="Include identity and timestamp attributes.")
]
JsonOpt = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]
ExportOpt = Annotated[
    Path | None, typer.Option("--export", help="Also write XLSX and PDF to this folder.")
]
FormatOpt = Annotated[str, typer.Option("--format", help="Export formats: xlsx,pdf.")]


def _fail(message: str, code: int = 2) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def _profile(store: ProfileStore, name: str | None) -> Profile:
    if not name:
        _fail(t("cli.missing_profile"))
    try:
        return store.get(name)
    except ConfigError as exc:
        _fail(str(exc))
    raise AssertionError("unreachable")


def targets_for(names: list[str], profile: Profile, other: Profile | None) -> list[Target]:
    """Names on ``profile``; with ``other``, one name is read from both profiles and
    with several names the last one is read from ``other``."""
    if other is None:
        return [Target(profile, n) for n in names]
    if len(names) == 1:
        return [Target(profile, names[0]), Target(other, names[0])]
    return [Target(profile, n) for n in names[:-1]] + [Target(other, names[-1])]


def as_json(comparison: Comparison, *, only_differences: bool) -> dict[str, Any]:
    return {
        "kind": comparison.kind,
        "objects": [{"name": e.name, "profile": e.source} for e in comparison.entities],
        "differences": comparison.differences,
        "sections": [
            {
                "id": s.id,
                "hidden": s.hidden,
                "rows": [
                    {"key": r.key, "status": r.status, "values": display_values(r)}
                    for r in s.rows
                    if r.differs or not only_differences
                ],
            }
            for s in comparison.sections
        ],
    }


SYMBOL = {"same": "=", "different": "≠", "missing": "±"}


def print_comparison(comparison: Comparison, *, only_differences: bool) -> None:
    labels = comparison.labels()
    width = max(len(label) for label in labels)
    for section in comparison.sections:
        counts = section.counts()
        typer.secho(
            t(
                "cmp.section_summary",
                title=t(section_title(section.id)),
                different=counts["different"] + counts["missing"],
                same=counts["same"],
                hidden=section.hidden,
            ),
            bold=True,
        )
        shown = 0
        kind = comparison.kind
        for row in sorted(section.rows, key=lambda r, s=section.id: words.sort_key(kind, s, r)):
            if only_differences and not row.differs:
                continue
            shown += 1
            key = words.key_text(kind, section.id, row.key)
            name = f" ({row.key})" if key != display_key(row.key) else ""
            typer.echo(f"{SYMBOL[row.status]} {key}{name}  [{status_text(row.status)}]")
            for label, cell in zip(labels, words.cells(kind, section.id, row), strict=True):
                text = cell.replace("\n", ", ") if cell else "—"
                typer.echo(f"    {label.ljust(width)}  {text}")
        if not shown:
            typer.echo("  " + t("cmp.nothing_to_show"))
        typer.echo("")


def _confirm_delegation(targets: list[Target], options: Options, *, yes: bool) -> None:
    """Calendars of others open only with write mode and after confirmation (audited)."""
    try:
        change = events_access_change(targets, options)
    except ValueError as exc:
        _fail(str(exc))
    if not change.lines:
        return  # user profiles: own calendar only, no delegated access
    for p in {tp.profile.id: tp.profile for tp in targets if tp.profile.use_admin}.values():
        try:
            require_write_mode(p)
        except WriteModeDisabled:
            _fail(t("write.disabled", name=p.name))
    for line in change.describe(max_lines=100):
        typer.echo(line, err=True)
    if not yes:
        typer.confirm(t("write.confirm"), abort=True, err=True)


def _run(
    kind: str,
    names: list[str],
    profile_name: str | None,
    other_name: str | None,
    *,
    options: Options,
    show_all: bool,
    as_json_out: bool,
    yes: bool = False,
    export: Path | None,
    formats: str,
) -> None:
    store = ProfileStore()
    profile = _profile(store, profile_name)
    other = _profile(store, other_name) if other_name else None
    targets = targets_for(names, profile, other)
    if len(targets) < 2:
        _fail(t("cmp.need_two"))
    fmts = tuple(f.strip().lower() for f in formats.split(",") if f.strip())
    if export is not None and (not fmts or any(f not in FORMATS for f in fmts)):
        _fail(t("cmp.bad_format", formats=",".join(FORMATS)))
    for p in {tp.profile.id: tp.profile for tp in targets}.values():
        if p.tls_mode is TlsMode.INSECURE:
            typer.secho(f"{p.name}: {t('tls.insecure_warning')}", fg=typer.colors.RED, err=True)
    if kind in DELEGATED_KINDS:
        _confirm_delegation(targets, options, yes=yes)
    try:
        comparison = run_comparison(
            kind, targets, lambda p: secrets.require_password(p.id), options
        )
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    except ValueError as exc:
        _fail(str(exc))
    only_diff = not show_all
    if as_json_out:
        typer.echo(json.dumps(as_json(comparison, only_differences=only_diff), indent=2))
    else:
        print_comparison(comparison, only_differences=only_diff)
        typer.secho(
            t("cmp.total", count=comparison.differences),
            fg=typer.colors.YELLOW if comparison.differences else typer.colors.GREEN,
        )
    if export is not None:
        report = to_report(
            comparison, only_differences=only_diff, host=profile.host, profile_name=profile.name
        )
        for path in write(report, export, fmts):
            typer.echo(t("report.saved", path=str(path)), err=as_json_out)
    raise typer.Exit(1 if comparison.differences else 0)


@compare_app.command("account")
def compare_accounts(
    names: NamesArg,
    profile: ProfileOpt = None,
    other_profile: OtherOpt = None,
    effective: Annotated[
        bool,
        typer.Option(
            "--effective/--set-only",
            help="Values inherited from the COS too, or only those set on the account.",
        ),
    ] = True,
    show_all: AllOpt = False,
    show_hidden: HiddenOpt = False,
    json_out: JsonOpt = False,
    export: ExportOpt = None,
    formats: FormatOpt = "xlsx,pdf",
) -> None:
    """Accounts: attributes, COS, aliases and list memberships."""
    _run(
        "account",
        names,
        profile,
        other_profile,
        options=Options(effective=effective, show_hidden=show_hidden),
        show_all=show_all,
        as_json_out=json_out,
        export=export,
        formats=formats,
    )


@compare_app.command("cos")
def compare_cos(
    names: NamesArg,
    profile: ProfileOpt = None,
    other_profile: OtherOpt = None,
    show_all: AllOpt = False,
    show_hidden: HiddenOpt = False,
    json_out: JsonOpt = False,
    export: ExportOpt = None,
    formats: FormatOpt = "xlsx,pdf",
) -> None:
    """Classes of service: every setting."""
    _run(
        "cos",
        names,
        profile,
        other_profile,
        options=Options(show_hidden=show_hidden),
        show_all=show_all,
        as_json_out=json_out,
        export=export,
        formats=formats,
    )


@compare_app.command("dl")
def compare_dls(
    names: NamesArg,
    profile: ProfileOpt = None,
    other_profile: OtherOpt = None,
    show_all: AllOpt = False,
    show_hidden: HiddenOpt = False,
    json_out: JsonOpt = False,
    export: ExportOpt = None,
    formats: FormatOpt = "xlsx,pdf",
) -> None:
    """Distribution lists: members, owners and settings."""
    _run(
        "dl",
        names,
        profile,
        other_profile,
        options=Options(show_hidden=show_hidden),
        show_all=show_all,
        as_json_out=json_out,
        export=export,
        formats=formats,
    )


def _day(value: str | None, what: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).astimezone()
    except ValueError:
        _fail(t("cal.bad_date", what=what, value=value))
    raise AssertionError("unreachable")


@compare_app.command("calendar")
def compare_calendars(
    names: NamesArg,
    profile: ProfileOpt = None,
    other_profile: OtherOpt = None,
    show_all: AllOpt = False,
    json_out: JsonOpt = False,
    export: ExportOpt = None,
    formats: FormatOpt = "xlsx,pdf",
) -> None:
    """Calendar permissions: which calendars each account shares, with whom and how."""
    _run(
        "calendar",
        names,
        profile,
        other_profile,
        options=Options(),
        show_all=show_all,
        as_json_out=json_out,
        export=export,
        formats=formats,
    )


@compare_app.command("events")
def compare_events(
    names: NamesArg,
    profile: ProfileOpt = None,
    other_profile: OtherOpt = None,
    start: Annotated[
        str | None, typer.Option("--from", help="First day (YYYY-MM-DD); default today.")
    ] = None,
    end: Annotated[
        str | None, typer.Option("--to", help="Day after the last one; default +31 days.")
    ] = None,
    folder: Annotated[
        str | None, typer.Option("--folder", help="One calendar (e.g. /Calendar); default all.")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for confirmation.")] = False,
    show_all: AllOpt = False,
    json_out: JsonOpt = False,
    export: ExportOpt = None,
    formats: FormatOpt = "xlsx,pdf",
) -> None:
    """Calendar events: missing, extra or changed meetings (delegated access, audited)."""
    _run(
        "events",
        names,
        profile,
        other_profile,
        options=Options(start=_day(start, "--from"), end=_day(end, "--to"), folder=folder),
        show_all=show_all,
        as_json_out=json_out,
        export=export,
        formats=formats,
        yes=yes,
    )
