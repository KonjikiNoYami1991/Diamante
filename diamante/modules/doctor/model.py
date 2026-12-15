"""Doctor findings: what was found, how serious it is, and why it matters."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any

from diamante.core.i18n import t


class Severity(IntEnum):
    OK = 0  # a check that passed (shown for DNS and certificates)
    INFO = 1
    WARNING = 2
    CRITICAL = 3

    @property
    def label(self) -> str:
        return t(f"doc.sev.{self.name.lower()}")


# check id -> section; the explanation of each check is the i18n key "doc.why.<check>"
CHECKS: dict[str, str] = {
    "forward_external": "directory",
    "forward_loop": "directory",
    "forward_unknown": "directory",
    "list_empty": "directory",
    "list_no_owner": "directory",
    "locked_in_list": "directory",
    "autoreply_long": "directory",
    "never_used": "directory",
    "password_expiring": "directory",
    "password_expired": "directory",
    "admin_inactive": "directory",
    "grants_closed": "access",
    "shares_closed": "access",
    "cert_expiry": "cert",
    "cert_untrusted": "cert",
    "cert_unreachable": "cert",
    "dns_split": "dns",
    "dns_mx": "dns",
    "dns_spf": "dns",
    "dns_dmarc": "dns",
    "dns_dkim": "dns",
    "dns_error": "dns",
}
SECTIONS = ("directory", "access", "cert", "dns")


@dataclass(frozen=True)
class Finding:
    check: str
    severity: Severity
    subject: str  # the account, list, domain or host:port concerned
    detail_key: str  # i18n key of the one-line description
    params: dict[str, Any] = field(default_factory=dict)

    @property
    def section(self) -> str:
        return CHECKS[self.check]

    @property
    def detail(self) -> str:
        return t(self.detail_key, **self.params)

    @property
    def explanation(self) -> str:
        return t(f"doc.why.{self.check}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "check": self.check,
            "section": self.section,
            "severity": self.severity.name,
            "subject": self.subject,
            "detail": self.detail,
            "params": self.params,
        }


@dataclass
class DoctorReport:
    findings: list[Finding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)  # a section that could not run
    notes: list[str] = field(default_factory=list)  # e.g. caps reached
    sections: tuple[str, ...] = ()
    # DNS servers asked by the DNS section; source "profile" or "system"
    dns_servers: tuple[str, ...] = ()
    dns_source: str = ""

    def dns_note(self) -> str | None:
        """Which DNS servers answered the DNS section (None when it did not run)."""
        if not self.dns_source:
            return None
        servers = ", ".join(self.dns_servers) or "?"
        return t(f"doc.note.dns_{self.dns_source}", servers=servers)

    def note_texts(self) -> list[str]:
        """The notes, translated, with the DNS servers line."""
        out = [t(n) for n in self.notes]
        dns = self.dns_note()
        return [*out, dns] if dns else out

    @property
    def worst(self) -> Severity:
        return max((f.severity for f in self.findings), default=Severity.OK)

    def count(self, severity: Severity) -> int:
        return sum(1 for f in self.findings if f.severity is severity)

    def problems(self) -> list[Finding]:
        return [f for f in self.findings if f.severity >= Severity.WARNING]

    def sorted(self) -> list[Finding]:
        return sorted(
            self.findings,
            key=lambda f: (-f.severity, SECTIONS.index(f.section), f.check, f.subject.lower()),
        )
