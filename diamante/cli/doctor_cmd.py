"""`diamante doctor ...`: consistency, expirations and DNS, explained (read-only).

``doctor run`` exit codes: 0 = no warning or critical finding, 1 = problems found,
2 = error. For monitoring use ``diamante check doctor|cert|dns``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from diamante.core import secrets
from diamante.core.errors import ConfigError
from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.tls import TlsMode
from diamante.modules.audit_reports.writers import FORMATS, write
from diamante.modules.doctor.export import to_report
from diamante.modules.doctor.model import SECTIONS, Finding, Severity
from diamante.modules.doctor.runner import run_doctor

doctor_app = typer.Typer(
    help="Consistency, expirations and DNS checks, each explained (read-only).",
    no_args_is_help=True,
)

ProfileOpt = Annotated[str | None, typer.Option("--profile", "-p", help="Profile name.")]
_COLORS = {
    Severity.CRITICAL: typer.colors.RED,
    Severity.WARNING: typer.colors.YELLOW,
    Severity.OK: typer.colors.GREEN,
}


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


def finding_line(f: Finding) -> str:
    return f"[{f.severity.label}] {t(f'doc.check.{f.check}')} — {f.subject}: {f.detail}"


@doctor_app.command("run")
def doctor_run(
    profile: ProfileOpt = None,
    section: Annotated[
        list[str] | None,
        typer.Option("--section", "-s", help="directory, access, cert, dns (repeatable)."),
    ] = None,
    domain: Annotated[
        list[str] | None,
        typer.Option("--domain", "-d", help="DNS: only these domains (repeatable)."),
    ] = None,
    dkim_selector: Annotated[
        list[str] | None,
        typer.Option(
            "--dkim-selector", help="selector or domain:selector (default: from the profile)."
        ),
    ] = None,
    dns_server: Annotated[
        list[str] | None,
        typer.Option(
            "--dns-server",
            help="DNS: ask this server, an IP address (repeatable; default: from the profile).",
        ),
    ] = None,
    problems: Annotated[
        bool, typer.Option("--problems", help="Only warnings and critical findings.")
    ] = False,
    explain: Annotated[bool, typer.Option("--explain", help="Why each finding matters.")] = False,
    json_out: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    export: Annotated[
        Path | None, typer.Option("--export", help="Also write a report to this folder.")
    ] = None,
    formats: Annotated[str, typer.Option("--format", "-f", help="xlsx,pdf")] = "xlsx,pdf",
) -> None:
    """Run the Doctor (by default every section)."""
    prof = _profile(profile)
    sections = tuple(dict.fromkeys(s.strip().lower() for s in section or [] if s.strip()))
    bad = [s for s in sections if s not in SECTIONS]
    if bad:
        _fail(t("doc.bad_section", sections=", ".join(bad), valid=", ".join(SECTIONS)))
    fmts = tuple(dict.fromkeys(f.strip().lower() for f in formats.split(",") if f.strip()))
    if export and (not fmts or any(f not in FORMATS for f in fmts)):
        _fail(t("cli.report_bad_format", valid=", ".join(FORMATS)))
    if prof.tls_mode is TlsMode.INSECURE:
        typer.secho(t("tls.insecure_warning"), fg=typer.colors.RED, err=True)
    try:
        selectors = (
            Profile.model_validate(
                {**prof.model_dump(), "dkim_selectors": dkim_selector}
            ).dkim_selectors
            if dkim_selector
            else None
        )
        servers = (
            Profile.model_validate({**prof.model_dump(), "dns_servers": dns_server}).dns_servers
            if dns_server
            else None
        )
        report = run_doctor(
            prof,
            lambda: secrets.require_password(prof.id),
            sections=sections or SECTIONS,
            domains=domain,
            dkim_selectors=selectors,
            dns_servers=servers,
            progress=lambda item: typer.echo(f"\r{item[:70]:<70}", nl=False, err=True),
        )
    except ValueError as exc:
        typer.echo(err=True)
        _fail(str(exc))
    typer.echo(f"\r{'':<70}\r", nl=False, err=True)
    shown = report.problems() if problems else report.findings
    shown = [f for f in report.sorted() if f in shown]
    if json_out:
        data = {
            "findings": [f.as_dict() | {"why": f.explanation} for f in shown],
            "errors": report.errors,
            "notes": report.note_texts(),
            "dns_servers": list(report.dns_servers),
        }
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    else:
        for f in shown:
            typer.secho(finding_line(f), fg=_COLORS.get(f.severity))
            if explain:
                typer.echo(f"    {f.explanation}")
        for note in report.note_texts():
            typer.secho(note, fg=typer.colors.YELLOW)
        for error in report.errors:
            typer.secho(t("doc.not_checked", detail=error), fg=typer.colors.RED)
        typer.echo(
            t(
                "doc.summary",
                critical=report.count(Severity.CRITICAL),
                warning=report.count(Severity.WARNING),
                info=report.count(Severity.INFO),
                ok=report.count(Severity.OK),
            )
        )
    if export:
        doc = to_report(report, host=prof.host, profile_name=prof.name)
        try:
            for path in write(doc, export, fmts):
                typer.echo(t("report.saved", path=str(path)), err=json_out)
        except OSError as exc:
            _fail(t("report.write_failed", detail=str(exc)))
    if report.errors and not report.findings:
        raise typer.Exit(2)
    raise typer.Exit(1 if report.problems() else 0)


@doctor_app.command("selectors")
def doctor_selectors(
    selectors: Annotated[
        list[str] | None, typer.Argument(help="selector or domain:selector; none = show.")
    ] = None,
    profile: ProfileOpt = None,
    clear: Annotated[bool, typer.Option("--clear", help="Remove every selector.")] = False,
) -> None:
    """Show or set the DKIM selectors saved in the profile."""
    prof = _profile(profile)
    if selectors or clear:
        try:
            updated = Profile.model_validate(
                {**prof.model_dump(), "dkim_selectors": [] if clear else selectors}
            )
            ProfileStore().update(updated)
        except (ValueError, ConfigError) as exc:
            _fail(str(exc))
        prof = updated
    if prof.dkim_selectors:
        for sel in prof.dkim_selectors:
            typer.echo(sel)
    else:
        typer.echo(t("doc.no_selectors"))


@doctor_app.command("dns-servers")
def doctor_dns_servers(
    servers: Annotated[list[str] | None, typer.Argument(help="IP addresses; none = show.")] = None,
    profile: ProfileOpt = None,
    clear: Annotated[bool, typer.Option("--clear", help="Use this computer's DNS again.")] = False,
) -> None:
    """Show or set the DNS servers the DNS checks ask (empty: this computer's DNS)."""
    prof = _profile(profile)
    if servers or clear:
        try:
            updated = Profile.model_validate(
                {**prof.model_dump(), "dns_servers": [] if clear else servers}
            )
            ProfileStore().update(updated)
        except (ValueError, ConfigError) as exc:
            _fail(str(exc))
        prof = updated
    if prof.dns_servers:
        for server in prof.dns_servers:
            typer.echo(server)
    else:
        typer.echo(t("doc.no_dns_servers"))
