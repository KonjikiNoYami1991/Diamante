"""`diamante reverse ...`: reverse searches starting from a person (read-only)."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from typing import Annotated

import typer

from diamante.cli.access_cmd import _fail, _profile
from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.tls import TlsMode
from diamante.modules.audit_reports.model import RunControl
from diamante.modules.reverse.api import SEARCHES, Link, Result, reverse
from diamante.modules.reverse.text import detail_text

reverse_app = typer.Typer(
    help="Reverse searches from a person: what they can open, for whom they can send, "
    "who forwards mail to them, where they appear (read-only).",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
JsonOpt = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]
AllDomainsOpt = Annotated[
    bool,
    typer.Option(
        "--all-domains", help="Walk the mailboxes of every domain, not only the person's."
    ),
]
NoWalkOpt = Annotated[
    bool,
    typer.Option(
        "--no-shares", help="Do not walk the mailboxes for folders shared with the person."
    ),
]
KINDS = {
    "access": ("grant", "share"),
    "send": ("send",),
    "forward": ("forward", "forward-hidden"),
    "appear": ("member", "owner", "alias", "contact"),
}


def link_line(link: Link) -> str:
    parts = [link.obj]
    if link.detail:
        parts.append(detail_text(link))
    if link.where:
        parts.append(link.where)
    if link.via:
        parts.append(t("who.via", via=link.via))
    return "  " + " — ".join(parts)


def print_result(result: Result, searches: tuple[str, ...]) -> None:
    typer.secho(t("rev.person_of", name=result.person.name), bold=True)
    for search in searches:
        links = result.of(search)
        typer.echo("")
        typer.secho(f"== {t(f'rev.tab.{search}')} ({len(links)})", bold=True)
        if not links:
            typer.echo("  " + t("rev.none"))
        for kind in KINDS[search]:
            group = sorted(
                (x for x in links if x.kind == kind), key=lambda x: (x.via != "", x.obj.lower())
            )
            if group:
                typer.echo(f" {t(f'rev.kind.{kind}')} ({len(group)})")
                for link in group:
                    typer.echo(link_line(link))
    typer.echo("")
    if result.walked:
        scope = t("rev.scope_all") if result.all_domains else result.person.domain
        typer.echo(t("rev.walked", count=result.mailboxes_walked, scope=scope))
    elif "access" in searches:
        typer.echo(t("rev.not_walked"))
    if result.truncated:
        typer.secho(t("rev.truncated"), fg=typer.colors.YELLOW)
    if result.mailboxes_failed:
        typer.secho(
            t("rev.failed_mailboxes", count=len(result.mailboxes_failed)), fg=typer.colors.YELLOW
        )


def _progress(done: int, total: int, item: str) -> None:
    if sys.stderr.isatty() and total:
        sys.stderr.write(f"\r{done}/{total} {item[:60]:<60}")
        if done >= total:
            sys.stderr.write("\n")
        sys.stderr.flush()


def _run(
    name: str,
    searches: tuple[str, ...],
    profile_name: str | None,
    *,
    all_domains: bool = False,
    walk_shares: bool = True,
    json_out: bool = False,
) -> None:
    prof = _profile(profile_name)
    if prof.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    client = SoapClient(prof, lambda: secrets.require_password(prof.id))
    try:
        client.login()
        result = reverse(
            client,
            name,
            searches,
            all_domains=all_domains,
            control=RunControl(progress=_progress),
            walk_shares=walk_shares,
        )
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
        return
    except ValueError as exc:
        _fail(str(exc))
        return
    finally:
        client.close()
    if json_out:
        data = {
            "person": asdict(result.person),
            "links": [asdict(link) for link in result.links],
            "shares_walked": result.walked,
            "mailboxes_walked": result.mailboxes_walked,
            "mailboxes_failed": result.mailboxes_failed,
            "truncated": result.truncated,
            "all_domains": result.all_domains,
        }
        typer.echo(json.dumps(data, indent=2))
    else:
        print_result(result, searches)


@reverse_app.command("all")
def reverse_all(
    name: str,
    profile: ProfileOpt = None,
    all_domains: AllDomainsOpt = False,
    no_shares: NoWalkOpt = False,
    json_out: JsonOpt = False,
) -> None:
    """All four searches about an account."""
    _run(
        name,
        SEARCHES,
        profile,
        all_domains=all_domains,
        walk_shares=not no_shares,
        json_out=json_out,
    )


@reverse_app.command("access")
def reverse_access(
    name: str,
    profile: ProfileOpt = None,
    all_domains: AllDomainsOpt = False,
    no_shares: NoWalkOpt = False,
    json_out: JsonOpt = False,
) -> None:
    """What the account can open: rights (also via its lists) and folders shared with it."""
    _run(
        name,
        ("access",),
        profile,
        all_domains=all_domains,
        walk_shares=not no_shares,
        json_out=json_out,
    )


@reverse_app.command("send")
def reverse_send(name: str, profile: ProfileOpt = None, json_out: JsonOpt = False) -> None:
    """For whom the account can send (sendAs, sendOnBehalfOf)."""
    _run(name, ("send",), profile, json_out=json_out)


@reverse_app.command("forward")
def reverse_forward(name: str, profile: ProfileOpt = None, json_out: JsonOpt = False) -> None:
    """Accounts and resources forwarding mail to the account (visible or hidden)."""
    _run(name, ("forward",), profile, json_out=json_out)


@reverse_app.command("appear")
def reverse_appear(name: str, profile: ProfileOpt = None, json_out: JsonOpt = False) -> None:
    """Where the account appears: lists (also nested), aliases, owned lists, resources."""
    _run(name, ("appear",), profile, json_out=json_out)
