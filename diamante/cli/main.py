"""`diamante` CLI.

Monitoring contract: ``diamante check <health|queue|quota|services|doctor|cert|dns|
forecast|lockouts|domain-limits>
--profile NAME [--warn N --crit N] [--json]`` -> exit 0 OK, 1 WARNING, 2 CRITICAL,
3 UNKNOWN, one-line summary on stdout.
"""

from __future__ import annotations

import contextlib
import json
import logging
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from diamante import APP_NAME, TAGLINE, TRADEMARK_NOTICE, __version__
from diamante.cli.access_cmd import access_app
from diamante.cli.accounts_cmd import account_app
from diamante.cli.bulk_cmd import bulk_app
from diamante.cli.calendar_cmd import calendar_app
from diamante.cli.compare_cmd import compare_app
from diamante.cli.doctor_cmd import doctor_app
from diamante.cli.domains_cmd import cos_app, domains_app
from diamante.cli.find_cmd import find_app
from diamante.cli.history_cmd import history_app
from diamante.cli.localize import localized
from diamante.cli.logins_cmd import logins_app
from diamante.cli.mailbox_cmd import mailbox_app
from diamante.cli.onboard_cmd import onboard_app
from diamante.cli.reverse_cmd import reverse_app
from diamante.cli.signatures_cmd import signature_app
from diamante.cli.snapshot_cmd import snapshot_app
from diamante.cli.watch_cmd import watch_app
from diamante.core import secrets
from diamante.core.connection import check_connection
from diamante.core.errors import ConfigError, DiamanteError
from diamante.core.i18n import set_language, t, tr
from diamante.core.profiles import (
    SUGGESTED_ADMIN_PORT,
    SUGGESTED_TIMEOUT,
    SUGGESTED_USER_PORT,
    Profile,
    ProfileStore,
)
from diamante.core.redact import install_log_redaction, redact
from diamante.core.role import Role, RoleReport, connection_text, detect_role, role_label
from diamante.core.scope import scope_of
from diamante.core.settings import load_settings
from diamante.core.soap import SoapClient
from diamante.core.tls import TlsMode
from diamante.core.values import human_size
from diamante.core.writes import PlannedChange, WriteModeDisabled, require_write_mode
from diamante.modules.audit_reports import default_output_folder
from diamante.modules.audit_reports.collectors import DEFAULT_INACTIVE_DAYS, REPORTS, run_report
from diamante.modules.audit_reports.model import RunControl
from diamante.modules.audit_reports.writers import FORMATS, write
from diamante.modules.health import api as health_api
from diamante.modules.health.checks import run_check, unknown
from diamante.modules.queue import actions as queue_actions
from diamante.modules.queue import api as queue_api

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
queue_app = typer.Typer(
    help="MTA mail queues: browse (read-only); actions need write mode.", no_args_is_help=True
)
app.add_typer(check_app, name="check")
app.add_typer(queue_app, name="queue")
app.add_typer(account_app, name="account")
app.add_typer(onboard_app, name="onboard")
app.add_typer(logins_app, name="logins")
app.add_typer(domains_app, name="domains")
app.add_typer(cos_app, name="cos")
app.add_typer(bulk_app, name="bulk")
app.add_typer(signature_app, name="signature")
app.add_typer(mailbox_app, name="mailbox")
app.add_typer(watch_app, name="watch")
app.add_typer(compare_app, name="compare")
app.add_typer(calendar_app, name="calendar")
app.add_typer(access_app, name="access")
app.add_typer(reverse_app, name="reverse")
app.add_typer(snapshot_app, name="snapshot")
app.add_typer(find_app, name="find")
app.add_typer(doctor_app, name="doctor")
app.add_typer(history_app, name="history")


def _store() -> ProfileStore:
    try:
        return ProfileStore()
    except ConfigError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(2) from exc


def _stdin_is_terminal() -> bool:
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):  # no stdin, or closed
        return False


def _ask_in_terminal(profile_id: str) -> str | None:
    """A password the profile does not save, typed in the terminal (prompt on stderr,
    so a check's one-line summary stays alone on stdout); kept for this run only."""
    try:
        profile = ProfileStore().get(profile_id)
    except ConfigError:
        return None
    try:
        typed = typer.prompt(
            t("password.prompt_label", name=profile.name, username=profile.username),
            hide_input=True,
            default="",
            show_default=False,
            err=True,
        )
    except typer.Abort:
        return None
    return typed or None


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
    # A profile that does not save its password: asked in the terminal; without one
    # (monitoring, scheduled tasks) it is an error, and `check` commands are UNKNOWN.
    secrets.set_asker(_ask_in_terminal if _stdin_is_terminal() else None)


@app.command()
def version() -> None:
    """Show version and legal notice."""
    typer.echo(f"{APP_NAME} {__version__} - {tr(TAGLINE)}")
    typer.echo(tr(TRADEMARK_NOTICE))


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
        mode = ("admin" if p.use_admin else "user") + (
            f"/{p.detected_role}" if p.detected_role else ""
        )
        port = p.admin_port if p.use_admin else p.user_port
        flags = []
        if p.tls_mode is TlsMode.INSECURE:
            flags.append(tr("TLS-INSECURE"))
        if p.write_mode_enabled:
            flags.append(tr("WRITE"))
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
    no_password: Annotated[
        bool, typer.Option(help="Do not save the password: it is asked when needed.")
    ] = False,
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


@profile_app.command("forget-password")
def profile_forget_password(name: str) -> None:
    """Delete the saved password of a profile: it is asked when needed from now on."""
    try:
        profile = _store().get(name)
    except ConfigError as exc:
        _fail(str(exc))
    secrets.delete_password(profile.id)
    typer.echo(t("cli.password_forgotten"))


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
    report = check_connection(profile, lambda: secrets.require_password(profile.id), with_role=True)
    if profile.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    if report.role is not None:
        _save_role(profile, report.role)
    if report.ok:
        typer.secho(connection_text(report), fg=typer.colors.GREEN)
        return
    _fail(t(f"conn.err.{report.error_kind}", detail=report.message))


def _save_role(profile: Profile, found: RoleReport) -> Profile:
    """The profile follows the detected role (use_admin included)."""
    if not found.ok or found.role is None:
        return profile
    return _store().update(profile.with_role(found.role.value, found.domains, found.all_domains))


@app.command()
def whoami(
    profile_name: Annotated[str, typer.Option("--profile", "-p", help="Profile name.")],
    as_json: Annotated[bool, typer.Option("--json", help="JSON output.")] = False,
) -> None:
    """Role of the profile's account (global admin, delegated admin or user) and, for a
    delegated admin, where it holds rights. Read-only; the profile follows the role."""
    try:
        profile = _store().get(profile_name)
    except ConfigError as exc:
        _fail(str(exc))
    found = detect_role(profile, lambda: secrets.require_password(profile.id))
    _save_role(profile, found)
    if as_json:
        typer.echo(json.dumps(found.to_dict(), indent=2))
        raise typer.Exit(0 if found.ok else 1)
    if not found.ok or found.role is None:
        for note in found.notes:
            typer.echo(f"  - {note}", err=True)
        _fail(t(f"conn.err.{found.error_kind}", detail=found.message))
    typer.echo(f"{found.account}: {role_label(found.role.value)}")
    if found.role is Role.DELEGATED:
        if not found.rights_known:
            typer.echo(t("role.rights_unknown", detail=found.rights_error or "?"))
        else:
            if found.all_domains:
                typer.echo(t("role.all_domains"))
            else:
                typer.echo(
                    t("role.domains", domains=", ".join(found.domains))
                    if found.domains
                    else t("role.no_domains")
                )
            for target in found.targets:
                parts = []
                if target.on_all:
                    parts.append(t("role.on_all"))
                if target.domains:
                    parts.append(t("role.in_domains", domains=", ".join(target.domains)))
                if target.entries:
                    parts.append(t("role.entries", count=len(target.entries)))
                typer.echo(f"  {target.type}: {'; '.join(parts)} ({target.rights})")
    typer.echo(t("role.steps"))
    for note in found.notes:
        typer.echo(f"  - {note}")


# checks that read the domains: a delegated admin is told which ones (core.scope)
DOMAIN_CHECKS = frozenset({"quota", "doctor", "dns", "domain-limits", "forecast"})


def _echo_check(result: Any, profile_name: str | None, as_json: bool) -> None:
    """The check's line (or JSON); for a domain check of a delegated admin, a second
    line (Nagios long output) or a ``scope`` key says which domains were read."""
    scope = None
    if profile_name and result.check in DOMAIN_CHECKS:
        try:
            scope = scope_of(ProfileStore().get(profile_name))
        except ConfigError:
            scope = None
    note = scope.note() if scope is not None else None
    if as_json:
        if note is None:
            typer.echo(result.to_json())
        else:
            data = json.loads(result.to_json())
            data["scope"] = scope.to_dict()
            typer.echo(json.dumps(data, ensure_ascii=False))
        return
    typer.echo(result.line())
    if note is not None:
        typer.echo(note)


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
    _echo_check(result, profile_name, as_json)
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


def _run_doctor_check(
    check: str,
    profile_name: str | None,
    warn: float | None,
    crit: float | None,
    as_json: bool,
    domains: list[str] | None = None,
    dns_servers: list[str] | None = None,
) -> None:
    from diamante.modules.doctor.checks import run_doctor_check

    if not profile_name:
        result = unknown(check, "missing --profile")
    else:
        try:
            profile = ProfileStore().get(profile_name)
        except ConfigError as exc:
            result = unknown(check, str(exc))
        else:
            servers = None
            if dns_servers:
                try:
                    servers = Profile.model_validate(
                        {**profile.model_dump(), "dns_servers": dns_servers}
                    ).dns_servers
                except ValueError as exc:
                    result = unknown(check, str(exc).splitlines()[0])
                    _echo_check(result, profile_name, as_json)
                    raise typer.Exit(result.exit_code) from None
            result = run_doctor_check(
                check,
                profile,
                lambda: secrets.require_password(profile.id),
                warn=warn,
                crit=crit,
                domains=domains,
                **({"dns_servers": servers} if servers else {}),
            )
    _echo_check(result, profile_name, as_json)
    raise typer.Exit(result.exit_code)


@check_app.command("doctor")
def check_doctor(profile: ProfileOpt = None, as_json: JsonOpt = False) -> None:
    """Directory consistency and leftover access (admin): worst finding sets the status."""
    _run_doctor_check("doctor", profile, None, None, as_json)


@check_app.command("cert")
def check_cert(
    profile: ProfileOpt = None,
    warn: Annotated[
        float | None, typer.Option("--warn", help="Warning: days left (default: profile).")
    ] = None,
    crit: Annotated[
        float | None, typer.Option("--crit", help="Critical: days left (default: profile).")
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """TLS certificate on the profile's user and admin ports: days before expiry, trust."""
    _run_doctor_check("cert", profile, warn, crit, as_json)


@check_app.command("dns")
def check_dns(
    profile: ProfileOpt = None,
    domain: Annotated[
        list[str] | None, typer.Option("--domain", "-d", help="Only these domains.")
    ] = None,
    dns_server: Annotated[
        list[str] | None,
        typer.Option("--dns-server", help="Ask this DNS server (IP; default: from the profile)."),
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """MX, SPF, DMARC and DKIM (selectors from the profile) of the domains."""
    _run_doctor_check("dns", profile, None, None, as_json, domain, dns_server)


@check_app.command("lockouts")
def check_lockouts(
    profile: ProfileOpt = None,
    warn: Annotated[
        float | None,
        typer.Option("--warn", help="Warning: locked-out accounts (default: profile)."),
    ] = None,
    crit: Annotated[
        float | None,
        typer.Option("--crit", help="Critical: locked-out accounts (default: profile)."),
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """Accounts locked out by failed logins (lockout still running)."""
    from diamante.modules.logins.checks import run_lockouts_check

    if not profile:
        result = unknown("lockouts", "missing --profile")
    else:
        try:
            prof = ProfileStore().get(profile)
        except ConfigError as exc:
            result = unknown("lockouts", str(exc))
        else:
            result = run_lockouts_check(
                prof, lambda: secrets.require_password(prof.id), warn=warn, crit=crit
            )
    _echo_check(result, profile, as_json)
    raise typer.Exit(result.exit_code)


@check_app.command("domain-limits")
def check_domain_limits(
    profile: ProfileOpt = None,
    warn: Annotated[
        float | None,
        typer.Option("--warn", help="Warning: % of an account limit used (default: profile)."),
    ] = None,
    crit: Annotated[
        float | None,
        typer.Option("--crit", help="Critical: % of an account limit used (default: profile)."),
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """Domains near their maximum number of accounts (domain or class of service limit)."""
    from diamante.modules.domains.checks import CHECK, run_domain_limits_check

    if not profile:
        result = unknown(CHECK, "missing --profile")
    else:
        try:
            prof = ProfileStore().get(profile)
        except ConfigError as exc:
            result = unknown(CHECK, str(exc))
        else:
            result = run_domain_limits_check(
                prof, lambda: secrets.require_password(prof.id), warn=warn, crit=crit
            )
    _echo_check(result, profile, as_json)
    raise typer.Exit(result.exit_code)


@check_app.command("forecast")
def check_forecast(
    profile: ProfileOpt = None,
    warn: Annotated[
        float | None, typer.Option("--warn", help="Warning: full within N days (default: profile).")
    ] = None,
    crit: Annotated[
        float | None,
        typer.Option("--crit", help="Critical: full within N days (default: profile)."),
    ] = None,
    record_first: Annotated[
        bool, typer.Option("--record", help="Record the measures first (reads the server).")
    ] = False,
    as_json: JsonOpt = False,
) -> None:
    """Mailboxes estimated full within N days, from the local history."""
    from diamante.modules.history.checks import eval_forecast

    if not profile:
        result = unknown("forecast", "missing --profile")
    else:
        try:
            prof = ProfileStore().get(profile)
        except ConfigError as exc:
            result = unknown("forecast", str(exc))
        else:
            result = eval_forecast(
                prof,
                lambda: secrets.require_password(prof.id),
                warn=warn,
                crit=crit,
                record_first=record_first,
            )
    _echo_check(result, profile, as_json)
    raise typer.Exit(result.exit_code)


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


# --------------------------------------------------------------------------- queue
ServerOpt = Annotated[str, typer.Option("--server", "-s", help="MTA server name.")]
QueueOpt = Annotated[str, typer.Option("--queue", "-q", help="Queue name (deferred, ...).")]
DryRunOpt = Annotated[
    bool, typer.Option("--dry-run", help="Show and log what would change; send nothing.")
]
YesOpt = Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for confirmation.")]


def _profile_or_fail(name: str | None) -> Profile:
    if not name:
        _fail(t("cli.missing_profile"), 2)
    try:
        return _store().get(name)
    except ConfigError as exc:
        _fail(str(exc), 2)
    raise AssertionError("unreachable")


def _client(profile: Profile) -> SoapClient:
    if profile.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    client = SoapClient(profile, lambda: secrets.require_password(profile.id))
    client.login()
    return client


def _parse_filters(raw: list[str] | None) -> dict[str, list[str]]:
    filters: dict[str, list[str]] = {}
    for item in raw or []:
        name, sep, value = item.partition("=")
        if not sep or name.strip() not in queue_api.FILTER_FIELDS or not value.strip():
            _fail(t("cli.queue_bad_filter", item=item, valid=", ".join(queue_api.FILTER_FIELDS)), 2)
        filters.setdefault(name.strip(), []).append(value.strip())
    return filters


def _fmt_time(dt: datetime | None) -> str:
    return dt.astimezone().strftime("%Y-%m-%d %H:%M") if dt else "-"


@queue_app.command("list")
def queue_list(profile: ProfileOpt = None, as_json: JsonOpt = False) -> None:
    """Message count of every queue on every MTA (GetMailQueueInfo)."""
    prof = _profile_or_fail(profile)
    try:
        with _client(prof) as client:
            infos = health_api.mail_queues_parallel(client, health_api.server_names(client, "mta"))
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    if as_json:
        typer.echo(
            json.dumps(
                [{"server": i.server, "queues": i.queues, "error": i.error} for i in infos],
                indent=2,
            )
        )
        return
    for i in infos:
        if i.error:
            typer.echo(f"{i.server}: ? {i.error}")
            continue
        parts = ", ".join(f"{k} {v}" for k, v in sorted(i.queues.items()))
        typer.echo(f"{i.server}: {i.total}  ({parts})")


@queue_app.command("show")
def queue_show(
    server: ServerOpt,
    queue: QueueOpt = "deferred",
    profile: ProfileOpt = None,
    filters: Annotated[
        list[str] | None,
        typer.Option(
            "--filter", help="field=value (repeatable): " + ", ".join(queue_api.FILTER_FIELDS) + "."
        ),
    ] = None,
    offset: Annotated[int, typer.Option(min=0)] = 0,
    limit: Annotated[int, typer.Option(min=1, max=1000)] = queue_api.DEFAULT_LIMIT,
    scan: Annotated[bool, typer.Option("--scan", help="Force a new queue scan.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Summary and messages of one queue (GetMailQueue)."""
    prof = _profile_or_fail(profile)
    parsed = _parse_filters(filters)
    try:
        queue_api.validate_queue_name(queue)
        with _client(prof) as client:
            page = queue_api.get_queue(
                client, server, queue, offset=offset, limit=limit, filters=parsed, scan=scan
            )
    except ValueError as exc:
        _fail(str(exc), 2)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    if as_json:
        data = asdict(page)
        typer.echo(json.dumps(data, indent=2, default=str))
        return
    typer.echo(
        t(
            "queue.header",
            queue=page.queue,
            server=page.server,
            total=page.total,
            time=_fmt_time(page.scan_time),
        )
    )
    if page.scanning:
        typer.secho(t("queue.scanning"), fg=typer.colors.YELLOW)
    for kind, entries in sorted(page.summaries.items()):
        top = ", ".join(f"{e.text} ({e.count})" for e in entries[:5])
        typer.echo(f"  [{t('queue.summary.' + kind)}] {top}")
    for item in page.items:
        typer.echo(
            f"{item.id}\t{_fmt_time(item.time)}\t{human_size(item.size)}\t{item.sender} → "
            f"{item.recipients}\t{item.reason}"
        )
    if page.more:
        typer.echo(t("queue.more", next=offset + len(page.items)))


def _do_write(prof: Profile, change: PlannedChange, dry_run: bool, yes: bool) -> None:
    for line in change.describe():
        typer.echo(line)
    if dry_run:
        typer.secho(t("write.dry_run_notice"), fg=typer.colors.YELLOW)
    else:
        try:
            require_write_mode(prof)
        except WriteModeDisabled:
            _fail(t("write.disabled", name=prof.name))
        if not yes:
            typer.confirm(t("write.confirm"), abort=True)
    try:
        if dry_run:  # nothing is sent: no login either
            result = queue_actions.run_action(None, prof, change, dry_run=True)
        else:
            with _client(prof) as client:
                result = queue_actions.run_action(client, prof, change, dry_run=False)
    except DiamanteError as exc:
        _fail(str(redact(str(exc))))
    typer.secho(t(f"write.result.{result}"), fg=typer.colors.GREEN)


@queue_app.command("action")
def queue_action_cmd(
    op: Annotated[str, typer.Argument(help="hold | release | requeue | delete")],
    server: ServerOpt,
    queue: QueueOpt,
    ids: Annotated[list[str], typer.Option("--id", help="Queue ID (repeatable).")],
    profile: ProfileOpt = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Hold / release / requeue / delete messages by ID (write mode)."""
    prof = _profile_or_fail(profile)
    try:
        change = queue_actions.plan_action(server, queue, op, ids)
    except ValueError as exc:
        _fail(str(exc), 2)
    _do_write(prof, change, dry_run, yes)


@queue_app.command("flush")
def queue_flush_cmd(
    server: ServerOpt,
    profile: ProfileOpt = None,
    dry_run: DryRunOpt = False,
    yes: YesOpt = False,
) -> None:
    """Retry delivery of every queued message on one MTA (postqueue -f, write mode)."""
    _do_write(_profile_or_fail(profile), queue_actions.plan_flush(server), dry_run, yes)


def safe_streams() -> None:
    """Replace, instead of crashing on, characters the output encoding lacks: a Windows
    console piped into another program (e.g. ``| findstr``) writes in its code page
    (cp850, cp1252), which has no ``≠`` and other symbols Diamante prints."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        with contextlib.suppress(ValueError, OSError):
            reconfigure(errors="replace")


def run() -> None:
    safe_streams()
    set_language(load_settings().language)
    localized(app)()


if __name__ == "__main__":
    run()
