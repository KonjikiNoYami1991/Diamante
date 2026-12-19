"""`diamante signature ...`: render templates (read-only) and push signatures."""

from __future__ import annotations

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
from diamante.core.writes import WriteModeDisabled, require_write_mode
from diamante.modules.audit_reports.model import RunControl
from diamante.modules.signatures import plans
from diamante.modules.signatures.template import PLACEHOLDERS, Template, TemplateError

signature_app = typer.Typer(
    help="Institutional signatures: preview (read-only), push (write mode).",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
AccountsOpt = Annotated[
    list[str] | None, typer.Option("--account", "-a", help="Account (repeatable).")
]
DomainOpt = Annotated[str | None, typer.Option(help="Every account of this domain.")]
HtmlOpt = Annotated[Path | None, typer.Option("--html", help="HTML template file (UTF-8).")]
TextOpt = Annotated[Path | None, typer.Option("--text", help="Text template file (UTF-8).")]
NameOpt = Annotated[str, typer.Option("--name", "-n", help="Signature name in the mailbox.")]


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


def _client(profile: Profile) -> SoapClient:
    if profile.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    client = SoapClient(profile, lambda: secrets.require_password(profile.id))
    client.login()
    return client


def _template(name: str, html: Path | None, text: Path | None) -> Template:
    try:
        return Template(
            name=name,
            html=html.read_text(encoding="utf-8") if html else None,
            text=text.read_text(encoding="utf-8") if text else None,
        )
    except (OSError, TemplateError) as exc:
        _fail(str(exc), 2)
    raise AssertionError("unreachable")


def _progress(done: int, total: int, item: str) -> None:
    typer.echo(f"\r{done}/{total} {item[:60]:<60}", nl=False, err=True)


@signature_app.command("placeholders")
def list_placeholders() -> None:
    """Placeholders usable in templates, as {{name}}."""
    for p in PLACEHOLDERS:
        typer.echo("{{" + p + "}}")


@signature_app.command("preview")
def preview_cmd(
    profile: ProfileOpt = None,
    accounts: AccountsOpt = None,
    domain: DomainOpt = None,
    html: HtmlOpt = None,
    text: TextOpt = None,
    name: NameOpt = "Signature",
    out: Annotated[
        Path | None, typer.Option(help="Write one rendered file per account here.")
    ] = None,
) -> None:
    """Render the template for each account from directory data (read-only)."""
    template = _template(name, html, text)
    prof = _profile(profile)
    try:
        with _client(prof) as client:
            targets = plans.preview(
                client,
                template,
                accounts=accounts,
                domain=domain,
                control=RunControl(progress=_progress),
            )
    except ValueError as exc:
        _fail(str(exc), 2)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    typer.echo(err=True)
    for target in targets:
        if target.rendered is None:
            typer.secho(f"{target.account}: {target.error}", fg=typer.colors.RED)
            continue
        missing = ", ".join(target.rendered.missing) or "-"
        typer.echo(f"{target.account}: {t('sig.missing')}: {missing}")
    if out:
        typer.echo(t("sig.saved", count=len(plans.save_preview(targets, out)), folder=out))
    first = next((x for x in targets if x.rendered), None)
    if first and not out:
        typer.echo(f"\n--- {first.account} ---")
        typer.echo(first.rendered.text if first.rendered.text is not None else first.rendered.html)


@signature_app.command("push")
def push_cmd(
    name: NameOpt,
    profile: ProfileOpt = None,
    accounts: AccountsOpt = None,
    domain: DomainOpt = None,
    html: HtmlOpt = None,
    text: TextOpt = None,
    overwrite: Annotated[
        bool, typer.Option(help="Replace an existing signature with the same name.")
    ] = False,
    set_default: Annotated[
        bool, typer.Option(help="Make it the default for new mail and replies.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Read mailboxes and show the diff; change nothing.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for confirmation.")] = False,
) -> None:
    """Push the signature: delegated access to each mailbox (write mode required)."""
    template = _template(name, html, text)
    prof = _profile(profile)
    try:
        require_write_mode(prof)  # delegated access, even for a dry run
    except WriteModeDisabled:
        _fail(t("sig.write_mode_needed", name=prof.name))
    control = RunControl(progress=_progress)
    try:
        with _client(prof) as client:
            targets = plans.preview(
                client, template, accounts=accounts, domain=domain, control=control
            )
            typer.echo(err=True)
            typer.echo(t("sig.delegation_notice", count=len(targets)))
            if not yes:
                typer.confirm(t("sig.confirm_delegation"), abort=True)
            decisions = plans.analyse(
                client,
                prof,
                template,
                targets,
                overwrite=overwrite,
                set_default=set_default,
                control=control,
            )
            typer.echo(err=True)
            for d in decisions:
                color = {plans.ERROR: typer.colors.RED, plans.EXISTS: typer.colors.YELLOW}.get(
                    d.action
                )
                typer.secho(
                    f"[{plans.action_text(d.action)}] {d.account}"
                    + (f"  {d.message}" if d.message else ""),
                    fg=color,
                )
                for line in d.diff_lines():
                    typer.echo(f"    {line}")
            todo = plans.changes(template, decisions)
            if not todo:
                typer.echo(t("account.nothing_to_do"))
                return
            if dry_run:
                typer.secho(t("write.dry_run_notice"), fg=typer.colors.YELLOW)
            elif not yes:
                typer.confirm(t("sig.confirm_push", count=len(todo)), abort=True)
            results = plans.push(
                None if dry_run else client,
                prof,
                template,
                decisions,
                dry_run=dry_run,
                control=control,
            )
    except ValueError as exc:
        _fail(str(exc), 2)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    typer.echo(err=True)
    failed = [r for r in results if r[1] not in ("ok", "dry-run")]
    for account, result in results:
        typer.secho(
            f"{account}: {plans.push_result_text(result)}",
            fg=typer.colors.RED if (account, result) in failed else typer.colors.GREEN,
        )
    if failed:
        _fail(t("sig.some_failed", count=len(failed)))
