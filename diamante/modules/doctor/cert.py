"""Doctor: the TLS certificate the server presents on the profile's ports (read-only).

A TLS handshake is opened and closed right away: nothing is sent over it. The expiry date
is read from the certificate itself (a small DER reader, no extra dependency), so it is
known even when the certificate is not trusted; trust is checked separately with the
profile's TLS settings (system store or CA bundle; nothing is checked in insecure mode).
"""

from __future__ import annotations

import socket
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.tls import TlsMode
from diamante.modules.doctor.model import Finding, Severity


class CertError(ValueError):
    pass


# --------------------------------------------------------------------------- DER
def _read(data: bytes, pos: int) -> tuple[int, int, int]:
    """(tag, start of content, end of content) of the DER element at ``pos``."""
    if pos + 2 > len(data):
        raise CertError(tr("truncated certificate"))
    tag, length = data[pos], data[pos + 1]
    pos += 2
    if length & 0x80:
        size = length & 0x7F
        if size == 0 or size > 4 or pos + size > len(data):
            raise CertError(tr("bad length"))
        length = int.from_bytes(data[pos : pos + size], "big")
        pos += size
    end = pos + length
    if end > len(data):
        raise CertError(tr("truncated certificate"))
    return tag, pos, end


def _time(tag: int, raw: bytes) -> datetime:
    text = raw.decode("ascii")
    if tag == 0x17:  # UTCTime YYMMDDHHMMSSZ
        year = int(text[:2])
        text = f"{1900 + year if year >= 50 else 2000 + year}{text[2:]}"
    elif tag != 0x18:  # GeneralizedTime YYYYMMDDHHMMSSZ
        raise CertError(tr("unexpected time type"))
    return datetime.strptime(text[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)


def validity(der: bytes) -> tuple[datetime, datetime]:
    """(notBefore, notAfter) of an X.509 certificate in DER form."""
    try:
        _, cert_start, _ = _read(der, 0)  # Certificate
        _, pos, _ = _read(der, cert_start)  # TBSCertificate
        tag, _, end = _read(der, pos)
        if tag == 0xA0:  # [0] version
            pos = end
        for _ in range(3):  # serialNumber, signature, issuer
            _, _, pos = _read(der, pos)
        tag, start, _ = _read(der, pos)  # validity
        if tag != 0x30:
            raise CertError(tr("validity not found"))
        t1, s1, e1 = _read(der, start)
        t2, s2, e2 = _read(der, e1)
        return _time(t1, der[s1:e1]), _time(t2, der[s2:e2])
    except (UnicodeDecodeError, ValueError) as exc:
        raise CertError(tr("unreadable certificate: {exc}", exc=exc)) from exc


# --------------------------------------------------------------------------- network
@dataclass(frozen=True)
class CertInfo:
    host: str
    port: int
    not_after: datetime | None = None
    trusted: bool | None = None  # None = not checked (insecure profile)
    trust_error: str = ""
    error: str = ""


def _peer_der(host: str, port: int, timeout: float) -> bytes:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # only to read the certificate; nothing is sent
    with (
        socket.create_connection((host, port), timeout=timeout) as sock,
        ctx.wrap_socket(sock, server_hostname=host) as tls,
    ):
        der = tls.getpeercert(binary_form=True)
    if not der:
        raise CertError(tr("no certificate presented"))
    return der


def _trust(profile: Profile, port: int) -> tuple[bool | None, str]:
    if profile.tls_mode is TlsMode.INSECURE:
        return None, ""
    cafile = profile.ca_bundle_path if profile.tls_mode is TlsMode.CA_BUNDLE else None
    try:
        ctx = ssl.create_default_context(cafile=cafile)
        with (
            socket.create_connection((profile.host, port), timeout=profile.timeout) as sock,
            ctx.wrap_socket(sock, server_hostname=profile.host),
        ):
            return True, ""
    except ssl.SSLCertVerificationError as exc:
        return False, exc.verify_message or str(exc)
    except (ssl.SSLError, OSError) as exc:
        return False, str(exc)


Fetcher = Callable[[Profile, int], CertInfo]


def fetch(profile: Profile, port: int) -> CertInfo:
    try:
        der = _peer_der(profile.host, port, profile.timeout)
        _, not_after = validity(der)
    except (OSError, ssl.SSLError, CertError) as exc:
        return CertInfo(profile.host, port, error=str(exc))
    trusted, why = _trust(profile, port)
    return CertInfo(profile.host, port, not_after, trusted, why)


def cert_findings(
    profile: Profile, *, fetcher: Fetcher = fetch, now: datetime | None = None
) -> list[Finding]:
    now = now or datetime.now(UTC)
    th = profile.thresholds
    out: list[Finding] = []
    for port in dict.fromkeys((profile.user_port, profile.admin_port)):
        info = fetcher(profile, port)
        subject = f"{info.host}:{port}"
        if info.error or info.not_after is None:
            out.append(
                Finding(
                    "cert_unreachable",
                    Severity.CRITICAL,
                    subject,
                    "doc.f.cert_unreachable",
                    {"error": info.error or "?"},
                )
            )
            continue
        days = int((info.not_after - now).total_seconds() // 86400)
        date = info.not_after.astimezone().strftime("%Y-%m-%d")
        if info.not_after <= now:
            sev, key = Severity.CRITICAL, "doc.f.cert_expired"
        elif days <= th.cert_crit_days:
            sev, key = Severity.CRITICAL, "doc.f.cert_expiring"
        elif days <= th.cert_warn_days:
            sev, key = Severity.WARNING, "doc.f.cert_expiring"
        else:
            sev, key = Severity.OK, "doc.f.cert_ok"
        out.append(Finding("cert_expiry", sev, subject, key, {"date": date, "days": days}))
        if info.trusted is False:
            out.append(
                Finding(
                    "cert_untrusted",
                    Severity.CRITICAL,
                    subject,
                    "doc.f.cert_untrusted",
                    {"error": info.trust_error},
                )
            )
        elif info.trusted is None:
            out.append(Finding("cert_untrusted", Severity.INFO, subject, "doc.f.cert_not_checked"))
    return out
