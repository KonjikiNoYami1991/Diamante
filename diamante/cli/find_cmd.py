"""`diamante find ...`: search everywhere, address owners, alias conflicts, nested lists.

Read-only. Exit codes: ``owner`` 0 = one owner and no problem, 1 = nobody / a conflict /
a dangling alias; ``conflicts`` 0 = none, 1 = some; ``tree`` 0 = no cycle, 1 = cycles;
2 = error everywhere.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Annotated, Any

import typer

from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.tls import TlsMode
from diamante.modules.finder import api

find_app = typer.Typer(
    help="Search accounts, lists, aliases and resources; nested lists (read-only).",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
DomainOpt = Annotated[str | None, typer.Option("--domain", "-d", help="Only this domain.")]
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


def _with_client(profile_name: str | None, work: Any) -> Any:
    profile = _profile(profile_name)
    if profile.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    client = SoapClient(profile, lambda: secrets.require_password(profile.id))
    try:
        client.login()
        return work(client)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    except ValueError as exc:
        _fail(str(exc))
    finally:
        client.close()
    raise AssertionError("unreachable")


def entry_line(entry: api.DirEntry) -> str:
    parts = [f"[{t(f'find.kind.{entry.kind}')}]", entry.name]
    if entry.kind == "alias":
        parts.append(t("find.points_to", target=entry.target or "?"))
    if entry.display:
        parts.append(f"({entry.display})")
    if entry.status:
        parts.append(f"<{entry.status}>")
    if entry.dynamic:
        parts.append(t("find.dynamic"))
    return " ".join(parts)


def _kinds(raw: list[str] | None) -> tuple[str, ...]:
    kinds = tuple(dict.fromkeys(k.strip().lower() for k in raw or [] if k.strip()))
    bad = [k for k in kinds if k not in api.KINDS]
    if bad:
        _fail(t("find.bad_kind", kinds=", ".join(bad), valid=", ".join(api.KINDS)))
    return kinds or api.KINDS


@find_app.command("text")
def find_text(
    text: str,
    profile: ProfileOpt = None,
    kind: Annotated[
        list[str] | None,
        typer.Option("--kind", "-k", help="account, dl, alias, resource (repeatable)."),
    ] = None,
    domain: DomainOpt = None,
    limit: Annotated[int, typer.Option(min=1, max=api.MAX_RESULTS)] = 200,
    json_out: JsonOpt = False,
) -> None:
    """Free text over address, aliases, name and display name of every object."""
    kinds = _kinds(kind)
    found = _with_client(
        profile,
        lambda c: api.search(c, text, kinds=kinds, domain=domain, max_results=limit),
    )
    if json_out:
        typer.echo(json.dumps([asdict(e) for e in found], indent=2, ensure_ascii=False))
        return
    for entry in found:
        typer.echo(entry_line(entry))
    typer.echo(t("find.count", count=len(found)))
    if len(found) >= limit:
        typer.secho(t("find.capped", limit=limit), fg=typer.colors.YELLOW)


@find_app.command("owner")
def find_owner(address: str, profile: ProfileOpt = None, json_out: JsonOpt = False) -> None:
    """Whose is this address? Reports conflicts and aliases that point nowhere."""
    result = _with_client(profile, lambda c: api.owner_of(c, address))
    problem = not result.owners or result.conflict or bool(result.dangling)
    if json_out:
        data = {
            "address": result.address,
            "owners": [asdict(o) for o in result.owners],
            "aliases": [asdict(a) for a in result.aliases],
            "conflict": result.conflict,
            "dangling": [a.name for a in result.dangling],
        }
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False))
        raise typer.Exit(1 if problem else 0)
    if not result.owners and not result.aliases:
        typer.echo(t("find.nobody", address=result.address))
    for entry in result.owners:
        typer.echo(entry_line(entry))
    for alias in result.aliases:
        typer.echo(entry_line(alias))
    if result.conflict:
        typer.secho(t("find.conflict"), fg=typer.colors.RED)
    for alias in result.dangling:
        typer.secho(t("find.dangling", alias=alias.name), fg=typer.colors.YELLOW)
    raise typer.Exit(1 if problem else 0)


@find_app.command("conflicts")
def find_conflicts(
    profile: ProfileOpt = None, domain: DomainOpt = None, json_out: JsonOpt = False
) -> None:
    """Addresses used by more than one object, and aliases pointing nowhere."""
    found = _with_client(profile, lambda c: api.conflicts(c, domain=domain))
    if json_out:
        typer.echo(json.dumps([asdict(c) for c in found], indent=2, ensure_ascii=False))
    elif not found:
        typer.secho(t("find.no_conflicts"), fg=typer.colors.GREEN)
    else:
        for c in found:
            typer.echo(f"[{t(f'find.conflict.{c.kind}')}] {c.address}: {', '.join(c.objects)}")
    raise typer.Exit(1 if found else 0)


@find_app.command("tree")
def find_tree(
    name: str,
    profile: ProfileOpt = None,
    recipients: Annotated[
        bool, typer.Option("--recipients", help="Only the people who actually get the mail.")
    ] = False,
    json_out: JsonOpt = False,
) -> None:
    """Members of a list with nested lists opened; cycles are reported."""
    tree = _with_client(profile, lambda c: api.dl_tree(c, name))
    if json_out:
        typer.echo(
            json.dumps(
                {
                    "root": asdict(tree.root),
                    "recipients": tree.recipients,
                    "cycles": tree.cycles,
                    "lists": tree.lists,
                    "truncated": tree.truncated,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    elif recipients:
        for address in tree.recipients:
            typer.echo(address)
    else:
        for depth, node in tree.root.walk():
            mark = "" if node.kind in ("list", "member") else f"  ({t(f'find.node.{node.kind}')})"
            prefix = "  " * depth + ("▸ " if node.kind == "list" else "· ")
            typer.echo(f"{prefix}{node.name}{mark}")
    if not json_out:
        typer.echo(t("find.tree_summary", people=len(tree.recipients), lists=tree.lists))
        for cycle in tree.cycles:
            typer.secho(t("find.cycle", chain=cycle), fg=typer.colors.YELLOW, err=recipients)
        if tree.truncated:
            typer.secho(t("find.truncated"), fg=typer.colors.YELLOW, err=recipients)
    raise typer.Exit(1 if tree.cycles else 0)
