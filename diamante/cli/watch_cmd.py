"""`diamante watch ...`: run the mailbox watcher in the foreground or once (for schedulers)."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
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
from diamante.modules.mailbox import access
from diamante.modules.watcher.rules import RULES
from diamante.modules.watcher.setup import WatchSpec, build_watcher, store_for

watch_app = typer.Typer(
    help="Watch a mailbox folder and run rules on new mail (read-only on the mailbox).",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
AccountOpt = Annotated[
    str | None,
    typer.Option("--account", "-a", help="Mailbox to watch (admin profiles: delegated access)."),
]
FolderOpt = Annotated[str, typer.Option(help="Folder path to watch.")]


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


def _event(line: str) -> None:
    typer.echo(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {line}")


@watch_app.command("rules")
def rules_cmd() -> None:
    """Available rules."""
    for rule_id, rule in RULES.items():
        typer.echo(f"{rule_id:<8} {t(rule.title_key)}")


@watch_app.command("run")
def run_cmd(
    out: Annotated[Path, typer.Option(help="Output folder for the rules' files.")],
    rule: Annotated[list[str], typer.Option("--rule", "-r", help="Rule (repeatable).")],
    profile: ProfileOpt = None,
    account: AccountOpt = None,
    folder: FolderOpt = "/Inbox",
    backlog: Annotated[
        int, typer.Option(min=0, max=1000, help="First run only: also process the N newest.")
    ] = 0,
    once: Annotated[
        bool, typer.Option("--once", help="Process what is new, then exit (for schedulers).")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for confirmation.")] = False,
) -> None:
    """Watch a folder until Ctrl+C (or, with --once, process new mail and exit)."""
    prof = _profile(profile)
    spec = WatchSpec(account, folder, tuple(rule), out, backlog)
    if prof.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    try:
        with SoapClient(prof, lambda: secrets.require_password(prof.id)) as client:
            if access.needs_delegation(client):
                if not account:
                    _fail(t("mbx.account_needed"), 2)
                if not prof.write_mode_enabled:
                    _fail(t("mbx.write_mode_needed", name=prof.name))
                typer.echo(access.access_change(account, spec.purpose()).summary)
                if not yes:
                    typer.confirm(t("mbx.confirm_delegation"), abort=True)
            client.login()
            watcher = build_watcher(client, prof, spec, on_event=_event)
            try:
                if once:
                    result = watcher.run_once()
                    typer.echo(t("watch.once_done", count=result.processed))
                    if result.rule_errors or result.message_errors:
                        _fail(t("watch.errors", count=result.rule_errors + result.message_errors))
                else:
                    typer.echo(t("watch.started"))
                    try:
                        watcher.run()
                    except KeyboardInterrupt:
                        watcher.stop()
            finally:
                if watcher.session is not client:
                    watcher.session.close()
    except (ValueError, WriteModeDisabled) as exc:
        _fail(str(exc), 2)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))


@watch_app.command("status")
def status_cmd(
    profile: ProfileOpt = None,
    account: AccountOpt = None,
    folder: FolderOpt = "/Inbox",
) -> None:
    """Checkpoint of a watch (local file; no server access)."""
    prof = _profile(profile)
    owner = account or prof.username
    store = store_for(prof, owner, "/" + folder.strip().strip("/"))
    if not store.path.exists():
        typer.echo(t("watch.never_run"))
        return
    for key, value in asdict(store.state).items():
        typer.echo(f"{key}: {value}")
