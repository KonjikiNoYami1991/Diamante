"""`diamante access ...`: who has access to an account, a list or a folder (read-only)."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Annotated

import typer

from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.tls import TlsMode
from diamante.modules.whohas.api import AccessEntry, lookup
from diamante.modules.whohas.text import permission_text, who_type_text

access_app = typer.Typer(
    help="Who has access to an account, a distribution list or a folder (read-only).",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
ExpandOpt = Annotated[
    bool, typer.Option("--expand", help="Also list the members of groups that have access.")
]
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


def entry_line(entry: AccessEntry) -> str:
    kind = who_type_text(entry.who_type)
    who = entry.who if entry.who_type in ("", "usr") else f"{entry.who} [{kind}]"
    parts = [who]
    if entry.permission:
        parts.append(permission_text(entry))
    parts.append(t("who.on", what=entry.what))
    if entry.via:
        parts.append(t("who.via", via=entry.via))
    return "  " + " — ".join(parts)


def print_entries(entries: list[AccessEntry]) -> None:
    if not entries:
        typer.echo(t("who.none"))
        return
    for kind in ("grant", "domain-grant", "owner", "share", "member"):
        group = [e for e in entries if e.kind == kind]
        if not group:
            continue
        typer.secho(f"{t(f'who.kind.{kind}')} ({len(group)})", bold=True)
        for entry in sorted(group, key=lambda e: (e.via != "", e.who.lower(), e.what)):
            typer.echo(entry_line(entry))
        typer.echo("")


def _run(
    target: str,
    name: str,
    profile_name: str | None,
    *,
    folder: str | None = None,
    expand: bool,
    include_members: bool = True,
    json_out: bool,
) -> None:
    profile = _profile(profile_name)
    if profile.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    client = SoapClient(profile, lambda: secrets.require_password(profile.id))
    try:
        client.login()
        entries = lookup(
            client, target, name, folder=folder, expand=expand, include_members=include_members
        )
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    except ValueError as exc:
        _fail(str(exc))
    finally:
        client.close()
    if json_out:
        typer.echo(json.dumps([asdict(e) for e in entries], indent=2))
    else:
        print_entries(entries)


@access_app.command("account")
def access_account(
    name: str, profile: ProfileOpt = None, expand: ExpandOpt = False, json_out: JsonOpt = False
) -> None:
    """Grants on the account and its domain, and the folders it shares."""
    _run("account", name, profile, expand=expand, json_out=json_out)


@access_app.command("dl")
def access_dl(
    name: str,
    profile: ProfileOpt = None,
    members: Annotated[
        bool, typer.Option("--members/--no-members", help="List who receives its mail.")
    ] = True,
    expand: ExpandOpt = False,
    json_out: JsonOpt = False,
) -> None:
    """Grants on the list, its owners and its members."""
    _run("dl", name, profile, expand=expand, include_members=members, json_out=json_out)


@access_app.command("folder")
def access_folder(
    owner: str,
    folder: str,
    profile: ProfileOpt = None,
    expand: ExpandOpt = False,
    json_out: JsonOpt = False,
) -> None:
    """Who a folder (and its subfolders) is shared with, e.g. /Calendar."""
    _run("folder", owner, profile, folder=folder, expand=expand, json_out=json_out)
