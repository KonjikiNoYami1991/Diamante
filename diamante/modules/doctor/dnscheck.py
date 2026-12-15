"""Doctor: the mail DNS records of a domain, read and explained (read-only).

Uses ``dnspython`` with the resolver configured on this computer, or with the DNS servers
saved in the profile (no public resolver is hardcoded). Records read: ``SOA`` of the
domain (to notice an internal "split DNS" copy of the zone), ``MX`` (and ``A``/``AAAA``
of each mail host), ``TXT`` of the domain (SPF, RFC 7208), ``TXT`` of
``_dmarc.<domain>`` (DMARC, RFC 7489) and ``TXT`` of ``<selector>._domainkey.<domain>``
for the DKIM selectors given by the user (RFC 6376: selectors cannot be discovered from
DNS).
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable, Sequence

from diamante.modules.doctor.model import Finding, Severity

Lookup = Callable[[str, str], list[str]]
SPF_LOOKUP_LIMIT = 10  # RFC 7208 section 4.6.4
# Name suffixes that never exist in public DNS (RFC 6762 .local, RFC 8375 home.arpa,
# ICANN SAC-113 .internal) and names commonly used inside companies.
INTERNAL_SUFFIXES = (
    "local",
    "localdomain",
    "internal",
    "home.arpa",
    "lan",
    "home",
    "corp",
    "intranet",
    "private",
)
_SPF_LOOKUPS = re.compile(r"^[+?~-]?(include:|a\b|a:|a/|mx\b|mx:|mx/|ptr|exists:|redirect=)", re.I)


class DnsError(Exception):
    """The resolver failed (timeout, no reachable name server): the answer is unknown."""


def system_servers() -> list[str]:
    """The DNS servers this computer is configured with (empty when unknown)."""
    import dns.resolver

    try:
        return [str(s) for s in dns.resolver.Resolver().nameservers]
    except Exception:  # no readable resolver configuration
        return []


def system_lookup(timeout: float = 10.0, servers: Sequence[str] = ()) -> Lookup:
    """A lookup function using ``servers`` or, when empty, the system resolver."""
    import dns.exception
    import dns.resolver

    if servers:
        resolver = dns.resolver.Resolver(configure=False)
        resolver.nameservers = list(servers)
    else:
        resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout

    def lookup(name: str, rdtype: str) -> list[str]:
        try:
            answer = resolver.resolve(name, rdtype)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return []
        except (dns.exception.Timeout, dns.resolver.NoNameservers) as exc:
            raise DnsError(f"{name} {rdtype}: {exc}") from exc
        except dns.exception.DNSException as exc:
            raise DnsError(f"{name} {rdtype}: {exc}") from exc
        out = []
        for rdata in answer:
            if rdtype == "TXT":
                out.append(b"".join(rdata.strings).decode("utf-8", "replace"))
            elif rdtype == "MX":
                out.append(f"{rdata.preference} {rdata.exchange.to_text(omit_final_dot=True)}")
            else:
                out.append(rdata.to_text())
        return out

    return lookup


def selectors_for(domain: str, selectors: list[str]) -> list[str]:
    """Profile/CLI entries "selector" (every domain) or "domain:selector"."""
    out = []
    for entry in selectors:
        dom, _, sel = entry.lower().rpartition(":")
        if (not dom or dom == domain.lower()) and sel not in out:
            out.append(sel)
    return out


def _tags(record: str) -> dict[str, str]:
    tags = {}
    for part in record.split(";"):
        key, sep, value = part.strip().partition("=")
        if sep:
            tags[key.strip().lower()] = value.strip()
    return tags


def internal_name(host: str) -> bool:
    """A host name that cannot be in public DNS (no dot, or an internal suffix)."""
    host = host.lower().rstrip(".")
    return "." not in host or any(host == s or host.endswith("." + s) for s in INTERNAL_SUFFIXES)


# Networks used inside companies (RFC 1918, shared CGNAT RFC 6598, unique local RFC 4193),
# plus loopback and link-local. Listed explicitly: ``ip_address().is_private`` also covers
# the documentation and reserved ranges.
INTERNAL_NETWORKS = tuple(
    ipaddress.ip_network(n)
    for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7")
)


def _private(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if ip.is_loopback or ip.is_link_local:
        return True
    return any(ip.version == n.version and ip in n for n in INTERNAL_NETWORKS)


def check_split(domain: str, lookup: Lookup) -> list[Finding]:
    """Warn when the zone's primary name server (SOA) is internal: split DNS.

    The resolver then answers from a company copy of the zone, whose SPF, DMARC and DKIM
    records may differ from the public ones other mail servers see.
    """
    soa = lookup(domain, "SOA")
    if not soa or not soa[0].split():
        return []
    mname = soa[0].split()[0].rstrip(".").lower()
    internal = internal_name(mname)
    if not internal:
        try:
            addresses = lookup(mname, "A") + lookup(mname, "AAAA")
        except DnsError:
            addresses = []  # the name server's own address is not needed for the rest
        internal = any(_private(a) for a in addresses)
    if not internal:
        return []
    return [Finding("dns_split", Severity.WARNING, domain, "doc.f.dns_split", {"mname": mname})]


def check_mx(domain: str, lookup: Lookup) -> list[Finding]:
    records = lookup(domain, "MX")
    if not records:
        return [Finding("dns_mx", Severity.CRITICAL, domain, "doc.f.mx_missing")]
    parsed = sorted(
        (int(p), h.lower()) for p, _, h in (r.partition(" ") for r in records) if p.isdigit()
    )
    if any(h in ("", ".") for _, h in parsed):
        return [Finding("dns_mx", Severity.WARNING, domain, "doc.f.mx_null")]
    out = []
    for _, host in parsed:
        if not lookup(host, "A") and not lookup(host, "AAAA"):
            out.append(
                Finding("dns_mx", Severity.CRITICAL, domain, "doc.f.mx_unresolved", {"host": host})
            )
    listing = ", ".join(f"{p} {h}" for p, h in parsed)
    if not out:
        out.append(Finding("dns_mx", Severity.OK, domain, "doc.f.mx_ok", {"mx": listing}))
    return out


def check_spf(domain: str, lookup: Lookup) -> list[Finding]:
    spf = [r for r in lookup(domain, "TXT") if r.lower().startswith("v=spf1")]
    if not spf:
        return [Finding("dns_spf", Severity.WARNING, domain, "doc.f.spf_missing")]
    if len(spf) > 1:
        return [
            Finding("dns_spf", Severity.CRITICAL, domain, "doc.f.spf_many", {"count": len(spf)})
        ]
    record = spf[0]
    terms = record.split()[1:]
    out = []
    last = next((x.lower() for x in terms if x.lower().lstrip("+?~-") == "all"), None)
    redirect = any(x.lower().startswith("redirect=") for x in terms)
    if last in ("all", "+all"):
        out.append(Finding("dns_spf", Severity.CRITICAL, domain, "doc.f.spf_pass_all"))
    elif last == "?all":
        out.append(Finding("dns_spf", Severity.WARNING, domain, "doc.f.spf_neutral"))
    elif last is None and not redirect:
        out.append(Finding("dns_spf", Severity.WARNING, domain, "doc.f.spf_no_all"))
    lookups = sum(1 for x in terms if _SPF_LOOKUPS.match(x))
    if lookups > SPF_LOOKUP_LIMIT:
        out.append(
            Finding("dns_spf", Severity.WARNING, domain, "doc.f.spf_lookups", {"count": lookups})
        )
    if not out:
        out.append(Finding("dns_spf", Severity.OK, domain, "doc.f.spf_ok", {"record": record}))
    return out


def check_dmarc(domain: str, lookup: Lookup) -> list[Finding]:
    name = f"_dmarc.{domain}"
    records = [r for r in lookup(name, "TXT") if r.replace(" ", "").lower().startswith("v=dmarc1")]
    if not records:
        return [Finding("dns_dmarc", Severity.WARNING, domain, "doc.f.dmarc_missing")]
    if len(records) > 1:
        return [Finding("dns_dmarc", Severity.CRITICAL, domain, "doc.f.dmarc_many")]
    tags = _tags(records[0])
    policy = tags.get("p", "").lower()
    out = []
    if policy not in ("none", "quarantine", "reject"):
        out.append(Finding("dns_dmarc", Severity.CRITICAL, domain, "doc.f.dmarc_bad_policy"))
    elif policy == "none":
        out.append(Finding("dns_dmarc", Severity.WARNING, domain, "doc.f.dmarc_none"))
    else:
        out.append(Finding("dns_dmarc", Severity.OK, domain, "doc.f.dmarc_ok", {"policy": policy}))
    if "rua" not in tags:
        out.append(Finding("dns_dmarc", Severity.INFO, domain, "doc.f.dmarc_no_rua"))
    return out


def check_dkim(domain: str, selectors: list[str], lookup: Lookup) -> list[Finding]:
    chosen = selectors_for(domain, selectors)
    if not chosen:
        return [Finding("dns_dkim", Severity.INFO, domain, "doc.f.dkim_no_selector")]
    out = []
    for sel in chosen:
        records = lookup(f"{sel}._domainkey.{domain}", "TXT")
        keys = [r for r in records if "p=" in r.replace(" ", "").lower()]
        if not keys:
            out.append(
                Finding(
                    "dns_dkim", Severity.WARNING, domain, "doc.f.dkim_missing", {"selector": sel}
                )
            )
            continue
        tags = _tags(keys[0])
        if not tags.get("p"):
            out.append(
                Finding(
                    "dns_dkim", Severity.WARNING, domain, "doc.f.dkim_revoked", {"selector": sel}
                )
            )
        else:
            out.append(
                Finding(
                    "dns_dkim",
                    Severity.OK,
                    domain,
                    "doc.f.dkim_ok",
                    {"selector": sel, "type": tags.get("k", "rsa")},
                )
            )
    return out


def dns_findings(domain: str, selectors: list[str], lookup: Lookup) -> list[Finding]:
    """Every DNS check of one domain; a resolver failure is reported, not raised."""
    domain = domain.strip().lower().rstrip(".")
    out: list[Finding] = []
    for check in (
        lambda: check_split(domain, lookup),
        lambda: check_mx(domain, lookup),
        lambda: check_spf(domain, lookup),
        lambda: check_dmarc(domain, lookup),
        lambda: check_dkim(domain, selectors, lookup),
    ):
        try:
            out += check()
        except DnsError as exc:
            out.append(
                Finding(
                    "dns_error", Severity.WARNING, domain, "doc.f.dns_error", {"error": str(exc)}
                )
            )
    return out
