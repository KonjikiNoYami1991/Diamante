"""`diamante snapshot ...`: save objects locally and compare them later with their live
state ("what changed since"). Read-only on the server.

``diff`` exit codes: 0 unchanged, 1 changed, 2 usage or connection error.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from diamante.cli.compare_cmd import as_json, print_comparison
from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.modules.audit_reports.writers import FORMATS, write
from diamante.modules.compare import snapshots
from diamante.modules.compare.export import to_report
from diamante.modules.compare.sources import (
    Options,
    Target,
    compare_with_snapshot,
    fetch_entities,
)

snapshot_app = typer.Typer(
    help="Save objects locally and compare them later with their live state.",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
KindArg = Annotated[str, typer.Argument(help="account, cos, dl or calendar.")]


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


def _kind(kind: str) -> str:
    if kind not in snapshots.KINDS:
        _fail(t("snap.bad_kind", kinds=", ".join(snapshots.KINDS)))
    return kind


@snapshot_app.command("save")
def save(
    kind: KindArg,
    names: Annotated[list[str], typer.Argument(help="One or more objects.")],
    profile: ProfileOpt = None,
) -> None:
    """Read the objects now and save them as snapshots (no secret is stored)."""
    kind = _kind(kind)
    prof = _profile(profile)
    try:
        entities = fetch_entities(
            kind,
            [Target(prof, n) for n in names],
            lambda p: secrets.require_password(p.id),
            Options(),
        )
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    except ValueError as exc:
        _fail(str(exc))
    for entity in entities:
        path = snapshots.save(entity, prof)
        typer.echo(t("snap.saved", name=entity.name, path=str(path)))


@snapshot_app.command("list")
def list_cmd(
    profile: ProfileOpt = None,
    kind: Annotated[str | None, typer.Option("--kind", help="Only this kind.")] = None,
    name: Annotated[str | None, typer.Option("--name", help="Only this object.")] = None,
) -> None:
    """Saved snapshots, newest first."""
    prof = _profile(profile)
    if name and not kind:
        _fail(t("snap.name_needs_kind"))
    found = snapshots.list_snapshots(prof, _kind(kind) if kind else None, name)
    if not found:
        typer.echo(t("snap.none"))
        return
    for info in found:
        typer.echo(
            f"{info.taken_at.astimezone():%Y-%m-%d %H:%M}  {info.kind:<8}  {info.name}"
            f"  ({info.path.name})"
        )


@snapshot_app.command("diff")
def diff(
    kind: KindArg,
    name: str,
    profile: ProfileOpt = None,
    at: Annotated[
        str, typer.Option("--at", help="'latest' or the start of a snapshot file name.")
    ] = snapshots.LATEST,
    show_all: Annotated[bool, typer.Option("--all", help="Also list what is unchanged.")] = False,
    show_hidden: Annotated[
        bool, typer.Option("--show-hidden", help="Include identity and timestamp attributes.")
    ] = False,
    json_out: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    export: Annotated[
        Path | None, typer.Option("--export", help="Also write XLSX and PDF to this folder.")
    ] = None,
    formats: Annotated[str, typer.Option("--format", help="Export formats: xlsx,pdf.")] = (
        "xlsx,pdf"
    ),
) -> None:
    """Compare a saved snapshot with the object as it is now."""
    kind = _kind(kind)
    prof = _profile(profile)
    fmts = tuple(f.strip().lower() for f in formats.split(",") if f.strip())
    if export is not None and (not fmts or any(f not in FORMATS for f in fmts)):
        _fail(t("cmp.bad_format", formats=",".join(FORMATS)))
    try:
        path = snapshots.find(prof, kind, name, at)
        comparison = compare_with_snapshot(
            kind,
            Target(prof, name),
            path,
            lambda p: secrets.require_password(p.id),
            Options(show_hidden=show_hidden),
            label=t("snap.label"),
        )
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    except ValueError as exc:
        _fail(str(exc))
    only_diff = not show_all
    if json_out:
        typer.echo(json.dumps(as_json(comparison, only_differences=only_diff), indent=2))
    else:
        print_comparison(comparison, only_differences=only_diff)
        typer.secho(
            t("snap.changes", count=comparison.differences),
            fg=typer.colors.YELLOW if comparison.differences else typer.colors.GREEN,
        )
    if export is not None:
        report = to_report(
            comparison, only_differences=only_diff, host=prof.host, profile_name=prof.name
        )
        for out in write(report, export, fmts):
            typer.echo(t("report.saved", path=str(out)), err=json_out)
    raise typer.Exit(1 if comparison.differences else 0)
