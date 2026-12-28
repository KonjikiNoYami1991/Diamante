"""Run the Doctor sections and gather their findings in one report."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from diamante.core.errors import DiamanteError
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.doctor import cert, directory, dnscheck
from diamante.modules.doctor.model import SECTIONS, DoctorReport

ClientFactory = Callable[[Profile, Callable[[], str]], SoapClient]
Progress = Callable[[str], None]


def _default_factory(profile: Profile, password: Callable[[], str]) -> SoapClient:
    return SoapClient(profile, password)


def run_doctor(
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    sections: tuple[str, ...] = SECTIONS,
    domains: list[str] | None = None,
    dkim_selectors: list[str] | None = None,
    progress: Progress | None = None,
    client_factory: ClientFactory = _default_factory,
    cert_fetcher: cert.Fetcher = cert.fetch,
    lookup: dnscheck.Lookup | None = None,
    dns_servers: list[str] | None = None,
    now: datetime | None = None,
) -> DoctorReport:
    """Run ``sections``; a section that fails is listed in ``errors``, the others go on.

    DNS checks the ``domains`` given, or every domain of the server (admin profile), asking
    ``dns_servers`` (default: the profile's; none: this computer's DNS).
    """
    unknown = [s for s in sections if s not in SECTIONS]
    if unknown or not sections:
        raise ValueError(tr("Unknown sections: {unknown}", unknown=", ".join(unknown) or "(none)"))
    now = now or datetime.now(UTC)
    report = DoctorReport(sections=tuple(s for s in SECTIONS if s in sections))
    step = progress or (lambda _s: None)
    selectors = profile.dkim_selectors if dkim_selectors is None else dkim_selectors
    needs_server = bool({"directory", "access"} & set(sections)) or (
        "dns" in sections and not domains
    )
    dns_domains = [d.strip().lower() for d in domains or [] if d.strip()]

    if needs_server:
        if not profile.use_admin:
            report.errors.append(tr("admin profile required for the directory checks"))
        else:
            try:
                with client_factory(profile, password_provider) as client:
                    client.login()
                    data = None
                    if {"directory", "access"} & set(sections):
                        data = directory.collect(client, progress=step)
                        if data.truncated_lists:
                            report.notes.append("doc.note.lists_capped")
                    if "directory" in sections and data is not None:
                        report.findings += directory.directory_findings(
                            data, profile.thresholds, now=now
                        )
                    if "access" in sections and data is not None:
                        found, capped = directory.access_findings(client, data, progress=step)
                        report.findings += found
                        if capped:
                            report.notes.append("doc.note.closed_capped")
                    if "dns" in sections and not dns_domains:
                        if data is not None:
                            dns_domains = sorted(data.domains)
                        else:
                            from diamante.modules.health.api import domain_names

                            dns_domains = [d.lower() for d in domain_names(client)]
            except DiamanteError as exc:
                report.errors.append(str(redact(str(exc))))

    if "cert" in sections:
        step("certificate")
        report.findings += cert.cert_findings(profile, fetcher=cert_fetcher, now=now)

    if "dns" in sections:
        servers = list(profile.dns_servers if dns_servers is None else dns_servers)
        report.dns_source = "profile" if servers else "system"
        report.dns_servers = tuple(servers or dnscheck.system_servers())
        resolve = lookup or dnscheck.system_lookup(profile.timeout, servers)
        for domain in dns_domains:
            step(domain)
            report.findings += dnscheck.dns_findings(domain, selectors, resolve)
    return report
