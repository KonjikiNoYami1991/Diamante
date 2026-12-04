"""`diamante` CLI.

Monitoring contract: ``diamante check <health|queue|quota|services>
--profile NAME [--warn N --crit N] [--json]`` -> exit 0 OK, 1 WARNING, 2 CRITICAL,
3 UNKNOWN, one-line summary on stdout.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Annotated

import typer

from diamante import APP_NAME, TAGLINE, TRADEMARK_NOTICE, __version__
from diamante.core import secrets
from diamante.core.connection import check_connection
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import set_language, t
from diamante.core.profiles import (
    SUGGESTED_ADMIN_PORT,
    SUGGESTED_TIMEOUT,
    SUGGESTED_USER_PORT,
    Profile,
    ProfileStore,
)
from diamante.core.redact import install_log_redaction, redact
from diamante.core.settings import load_settings
from diamante.core.tls import TlsMode
from diamante.modules.audit_reports import default_output_folder
from diamante.modules.audit_reports.collectors import DEFAULT_INACTIVE_DAYS, REPORTS, run_report
from diamante.modules.audit_reports.model import RunControl
from diamante.modules.audit_reports.writers import FORMATS, write
from diamante.modules.health.checks import run_check, unknown

app = typer.Typer(
    name="diamante",
    help=f"{APP_NAME} - {TAGLINE}.",
    no_args_is_help=True,
    add_completion=False,
)
profile_app = typer.Typer(
    help="Manage connection profiles (secrets stay in the OS keyring).", no_args_is_help=True
)
check_app = typer.Typer(
    help="Monitoring checks with Nagios-style exit codes.", no_args_is_help=True
)
app.add_typer(profile_app, name="profile")
app.add_typer(check_app, name="check")


def _store() -> ProfileStore:
    try:
        return ProfileStore()
    except ConfigError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc


def _fail(message: str, code: int = 1) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


@app.callback()
def _main(
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Debug logging (redacted).")
    ] = False,
) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    install_log_redaction()


@app.command()
def version() -> None:
    """Show version and legal notice."""
    typer.echo(f"{APP_NAME} {__version__} - {TAGLINE}")
    typer.echo(TRADEMARK_NOTICE)


# --------------------------------------------------------------------------- profiles
@profile_app.command("list")
def profile_list(
    as_json: Annotated[bool, typer.Option("--json", help="JSON output.")] = False,
) -> None:
    """List saved profiles."""
    profiles = _store().all()
    if as_json:
        typer.echo(json.dumps([p.model_dump(mode="json") for p in profiles], indent=2))
        return
    if not profiles:
        typer.echo(t("cli.no_profiles"))
        return
    for p in profiles:
        mode = "admin" if p.use_admin else "user"
        port = p.admin_port if p.use_admin else p.user_port
        flags = []
        if p.tls_mode is TlsMode.INSECURE:
            flags.append("TLS-INSECURE")
        if p.write_mode_enabled:
            flags.append("WRITE")
        if not secrets.has_password(p.id):
            flags.append(t("cli.no_password_flag"))
        extra = f"  [{', '.join(flags)}]" if flags else ""
        typer.echo(f"{p.name}\t{p.username}@{p.host}:{port}\t{mode}{extra}")


@profile_app.command("add")
def profile_add(
    name: Annotated[str, typer.Option(prompt=True, help="Profile name.")],
    host: Annotated[str, typer.Option(prompt=True, help="Server hostname (no scheme).")],
    username: Annotated[str, typer.Option(prompt=True, help="Account (user@domain).")],
    admin: Annotated[bool, typer.Option("--admin/--user", help="Admin or user login.")] = True,
    user_port: Annotated[int, typer.Option(prompt=True)] = SUGGESTED_USER_PORT,
    admin_port: Annotated[int, typer.Option(prompt=True)] = SUGGESTED_ADMIN_PORT,
    tls_mode: Annotated[TlsMode, typer.Option(case_sensitive=False)] = TlsMode.VERIFY,
    ca_bundle: Annotated[
        Path | None, typer.Option(help="CA bundle for tls-mode ca_bundle.")
    ] = None,
    timeout: Annotated[float, typer.Option()] = SUGGESTED_TIMEOUT,
    no_password: Annotated[bool, typer.Option(help="Do not ask for the password now.")] = False,
) -> None:
    """Create a profile; the password goes to the OS keyring."""
    store = _store()
    try:
        profile = Profile(
            name=name,
            host=host,
            username=username,
            use_admin=admin,
            user_port=user_port,
            admin_port=admin_port,
            tls_mode=tls_mode,
            ca_bundle_path=str(ca_bundle) if ca_bundle else None,
            timeout=timeout,
        )
        store.add(profile)
    except (ValueError, ConfigError) as exc:
        _fail(str(exc))
    if not no_password:
        password = typer.prompt(t("cli.password_prompt"), hide_input=True)
        secrets.set_password(profile.id, password)
    typer.echo(t("cli.profile_saved", name=profile.name))
    if profile.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED)


@profile_app.command("remove")
def profile_remove(
    name: str,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for confirmation.")] = False,
) -> None:
    """Delete a local profile and its keyring entry (nothing changes on the server)."""
    store = _store()
    try:
        profile = store.get(name)
    except ConfigError as exc:
        _fail(str(exc))
    if not yes:
        typer.confirm(t("cli.confirm_remove", name=profile.name), abort=True)
    store.remove(profile.id)
    secrets.delete_password(profile.id)
    typer.echo(t("cli.profile_removed", name=profile.name))


@profile_app.command("set-password")
def profile_set_password(name: str) -> None:
    """Store (or replace) the password of a profile in the OS keyring."""
    try:
        profile = _store().get(name)
    except ConfigError as exc:
        _fail(str(exc))
    password = typer.prompt(t("cli.password_prompt"), hide_input=True)
    secrets.set_password(profile.id, password)
    typer.echo(t("cli.password_saved"))


@profile_app.command("export")
def profile_export(
    dest: Path,
    name: Annotated[
        list[str] | None, typer.Option("--name", "-n", help="Only these profiles.")
    ] = None,
) -> None:
    """Export profiles to JSON (never includes passwords)."""
    try:
        count = _store().export_to(dest, name)
    except ConfigError as exc:
        _fail(str(exc))
    typer.echo(t("cli.exported", count=count, path=str(dest)))


@profile_app.command("import")
def profile_import(
    src: Path,
    overwrite: Annotated[bool, typer.Option(help="Replace profiles with the same name.")] = False,
) -> None:
    """Import profiles from JSON; files containing secrets are rejected."""
    try:
        imported = _store().import_from(src, overwrite=overwrite)
    except ConfigError as exc:
        _fail(str(exc))
    typer.echo(t("cli.imported", count=len(imported)))
    typer.echo(t("cli.imported_hint"))


@profile_app.command("test")
def profile_test(name: str) -> None:
    """Test connection: authenticate and read the server version."""
    try:
        profile = _store().get(name)
    except ConfigError as exc:
        _fail(str(exc))
    report = check_connection(profile, lambda: secrets.require_password(profile.id))
    if profile.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    if report.ok:
        typer.secho(
            t("conn.ok", version=report.version or "?", mode=report.mode), fg=typer.colors.GREEN
        )
        return
    _fail(t(f"conn.err.{report.error_kind}", detail=report.message))


# --------------------------------------------------------------------------- checks
def _run_check(
    check: str, profile_name: str | None, warn: float | None, crit: float | None, as_json: bool
) -> None:
    """Run a check and exit with its Nagios code. Every failure is UNKNOWN (3)."""
    if not profile_name:
        result = unknown(check, "missing --profile")
    else:
        try:
            profile = ProfileStore().get(profile_name)
        except ConfigError as exc:
            result = unknown(check, str(exc))
        else:
            result = run_check(
                check,
                profile,
                lambda: secrets.require_password(profile.id),
                warn=warn,
                crit=crit,
            )
    typer.echo(result.to_json() if as_json else result.line())
    raise typer.Exit(result.exit_code)


ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
WarnOpt = Annotated[
    float | None, typer.Option("--warn", help="Warning threshold (default: from profile).")
]
CritOpt = Annotated[
    float | None, typer.Option("--crit", help="Critical threshold (default: from profile).")
]
JsonOpt = Annotated[bool, typer.Option("--json", help="JSON output.")]


@check_app.command("health")
def check_health(
    profile: ProfileOpt = None,
    warn: WarnOpt = None,
    crit: CritOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Server health (CheckHealth): CRITICAL if the server reports not healthy."""
    _run_check("health", profile, warn, crit, as_json)


@check_app.command("queue")
def check_queue(
    profile: ProfileOpt = None,
    warn: WarnOpt = None,
    crit: CritOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Mail queues of every MTA (GetMailQueueInfo): thresholds on each server's total."""
    _run_check("queue", profile, warn, crit, as_json)


@check_app.command("quota")
def check_quota(
    profile: ProfileOpt = None,
    warn: WarnOpt = None,
    crit: CritOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Mailbox quota (GetQuotaUsage, all domains): thresholds in percent used."""
    _run_check("quota", profile, warn, crit, as_json)


@check_app.command("services")
def check_services(
    profile: ProfileOpt = None,
    warn: WarnOpt = None,
    crit: CritOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Services (GetServiceStatus): thresholds on the number of stopped services (1/1)."""
    _run_check("services", profile, warn, crit, as_json)


# --------------------------------------------------------------------------- reports
def _progress(done: int, total: int, item: str) -> None:
    typer.echo(f"\r{done}/{total} {item[:60]:<60}", nl=False, err=True)


@app.command("report")
def report_cmd(
    kind: Annotated[str, typer.Argument(help=f"One of: {', '.join(REPORTS)}.")],
    profile: ProfileOpt = None,
    domain: Annotated[str | None, typer.Option(help="Only this domain.")] = None,
    days: Annotated[
        int, typer.Option(min=1, help="inactive: days without login.")
    ] = DEFAULT_INACTIVE_DAYS,
    include_mailboxes: Annotated[
        bool, typer.Option(help="grants: also read the grants on every mailbox (slow).")
    ] = False,
    formats: Annotated[
        str, typer.Option("--format", "-f", help="Comma separated: xlsx,pdf.")
    ] = "xlsx,pdf",
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Output folder (default: profile).")
    ] = None,
) -> None:
    """Read-only audit report -> XLSX/PDF: inactive, grants, shares, dl, quota."""
    if kind not in REPORTS:
        _fail(t("cli.report_unknown", kind=kind, valid=", ".join(REPORTS)), 2)
    fmts = tuple(dict.fromkeys(f.strip().lower() for f in formats.split(",") if f.strip()))
    if not fmts or any(f not in FORMATS for f in fmts):
        _fail(t("cli.report_bad_format", valid=", ".join(FORMATS)), 2)
    if not profile:
        _fail(t("cli.missing_profile"), 2)
    try:
        prof = _store().get(profile)
    except ConfigError as exc:
        _fail(str(exc), 2)
    if prof.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    try:
        report = run_report(
            kind,
            prof,
            lambda: secrets.require_password(prof.id),
            control=RunControl(progress=_progress),
            domain=domain,
            days=days,
            include_mailboxes=include_mailboxes,
        )
    except DiamanteError as exc:
        typer.echo(err=True)
        _fail(str(redact(str(exc))))
    typer.echo(err=True)
    folder = output or default_output_folder(prof)
    try:
        paths = write(report, folder, fmts)
    except OSError as exc:
        _fail(t("report.write_failed", detail=str(exc)))
    for table in report.tables:
        typer.echo(f"{t(table.name_key)}: {len(table.rows)}")
    for path in paths:
        typer.echo(t("report.saved", path=str(path)))


def run() -> None:
    set_language(load_settings().language)
    app()


if __name__ == "__main__":
    run()
