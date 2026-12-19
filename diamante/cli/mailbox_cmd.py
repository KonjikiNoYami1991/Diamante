"""`diamante mailbox ...`: folders, search and export of a mailbox.

A user profile opens its own mailbox. An admin profile opens another account's mailbox
through delegated access: write mode, confirmation (unless --yes), audit log.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

from diamante.core import secrets
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.tls import TlsMode
from diamante.core.writes import WriteModeDisabled
from diamante.modules.mailbox import access, api, export

mailbox_app = typer.Typer(
    help="Mailbox: folders, search, export (another user's mailbox: delegated access).",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
AccountOpt = Annotated[
    str | None,
    typer.Option("--account", "-a", help="Mailbox to open (admin profiles: delegated access)."),
]
YesOpt = Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for confirmation.")]


def _fail(message: str, code: int = 1) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def _profile(name: str | None) -> Profile:
    if not name:
        _fail(t("cli.missing_profile"), 2)
    try:
        return ProfileStore().get(name)
    except ConfigError as exc:
        _fail(str(exc), 2)
    raise AssertionError("unreachable")


@contextmanager
def _mailbox(
    profile_name: str | None, account: str | None, purpose: str, yes: bool
) -> Iterator[tuple[Profile, SoapClient, str]]:
    prof = _profile(profile_name)
    if prof.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    try:
        with SoapClient(prof, lambda: secrets.require_password(prof.id)) as client:
            if access.needs_delegation(client):
                if not account:
                    _fail(t("mbx.account_needed"), 2)
                if not prof.write_mode_enabled:
                    _fail(t("mbx.write_mode_needed", name=prof.name))
                for line in access.access_change(account, purpose).describe():
                    typer.echo(line)
                if not yes:
                    typer.confirm(t("mbx.confirm_delegation"), abort=True)
            client.login()
            session = access.open_mailbox(client, prof, account, purpose=purpose)
            try:
                yield prof, session, account or prof.username
            finally:
                if session is not client:
                    session.close()
    except (ValueError, WriteModeDisabled) as exc:
        _fail(str(exc), 2)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))


@mailbox_app.command("folders")
def folders_cmd(
    profile: ProfileOpt = None,
    account: AccountOpt = None,
    yes: YesOpt = False,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """List the mail folders with message counts."""
    with _mailbox(profile, account, t("mbp.purpose.folders"), yes) as (_prof, session, _name):
        folders = [f for f in api.get_folders(session) if f.is_mail]
    if as_json:
        typer.echo(json.dumps([f.__dict__ for f in folders], indent=2))
        return
    for f in folders:
        typer.echo(f"{f.id:>6}  {f.count:>7}  {f.unread:>5}  {'  ' * f.depth}{f.path}")


@mailbox_app.command("search")
def search_cmd(
    profile: ProfileOpt = None,
    account: AccountOpt = None,
    query: Annotated[str, typer.Option("--query", "-q", help="Search query.")] = "",
    folder: Annotated[str | None, typer.Option(help="Folder path, e.g. /Inbox.")] = None,
    limit: Annotated[int, typer.Option(min=1, max=api.MAX_LIMIT)] = 50,
    offset: Annotated[int, typer.Option(min=0)] = 0,
    yes: YesOpt = False,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Search messages (read-only; never marks anything as read)."""
    q = api.build_query(query, folder)
    purpose = t("mbp.purpose.search", query=q)
    with _mailbox(profile, account, purpose, yes) as (_prof, session, _name):
        messages, more = api.search(session, q, limit=limit, offset=offset)
    if as_json:
        rows = [
            {
                "id": m.id,
                "date": m.date.isoformat() if m.date else None,
                "from": m.sender,
                "subject": m.subject,
                "size": m.size,
                "flags": m.flags,
            }
            for m in messages
        ]
        typer.echo(json.dumps({"messages": rows, "more": more}, indent=2, ensure_ascii=False))
        return
    for m in messages:
        date = m.date.strftime("%Y-%m-%d %H:%M") if m.date else "-"
        clip = "@" if m.has_attachment else " "
        typer.echo(f"{m.id:>8}  {date}  {clip} {m.sender[:30]:<30}  {m.subject[:70]}")
    if more:
        typer.echo(t("mbx.more", offset=offset + len(messages)))


@mailbox_app.command("export")
def export_cmd(
    out: Annotated[Path, typer.Option(help="Export folder (created if missing).")],
    profile: ProfileOpt = None,
    account: AccountOpt = None,
    ids: Annotated[list[str] | None, typer.Option("--id", help="Message ID (repeatable).")] = None,
    query: Annotated[str, typer.Option("--query", "-q")] = "",
    folder: Annotated[str | None, typer.Option(help="Folder path, e.g. /Inbox.")] = None,
    max_messages: Annotated[int, typer.Option("--max", min=1, max=10_000)] = 100,
    yes: YesOpt = False,
) -> None:
    """Export messages to EML + PDF + attachments (.p7m content extracted)."""
    if not ids and not query and not folder:
        _fail(t("mbx.export_what"), 2)
    purpose = t("mbp.purpose.export", path=out)
    with _mailbox(profile, account, purpose, yes) as (prof, session, name):
        targets = list(dict.fromkeys(ids or []))
        if not targets:
            found = api.search_all(
                session, api.build_query(query, folder), max_results=max_messages
            )
            targets = [m.id for m in found]
        typer.echo(t("mbx.exporting", count=len(targets), folder=out))
        failed = 0
        for i, msg_id in enumerate(targets, start=1):
            try:
                raw = api.get_raw(session, msg_id)
                result = export.export_message(raw, out, msg_id, account=name)
                typer.echo(f"{i}/{len(targets)} {msg_id} -> {result.folder}")
            except (DiamanteError, ValueError, OSError) as exc:
                failed += 1
                typer.secho(f"{i}/{len(targets)} {msg_id}: {redact(str(exc))}", fg="red")
        result_label = "ok" if not failed else f"error: {failed} failed"
        access.record_export(prof, name, out.resolve(), targets, result_label)
    if failed:
        _fail(t("mbx.some_failed", count=failed))
