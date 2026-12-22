"""Domain settings and class of service policies in words, for the GUI cards and the
CLI text output (no Qt here). Raw values (ids, TRUE/FALSE, bytes, durations, enum
codes) stay only in the "all attributes" view and in ``--json``.

Meanings from the attribute reference (https://docs.zextras.com/attr/index.html,
5.5.0): durations are ``{digits}{h|m|s|d|ms}``, seconds without a unit; a Trash or
Junk lifetime of 0 keeps every message; a lockout duration of 0 locks until an
administrator unlocks; ``zimbraGalMode`` zimbra / ldap / both; ``zimbraDomainType``
local / alias. Quotas of 0 mean no limit (admin guide, Domains > Details > Mailbox
Quota).
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from diamante.core.i18n import t
from diamante.core.values import as_int
from diamante.modules.domains import api

GIB = 1024**3
_DURATION = re.compile(r"^\s*(\d+)\s*(ms|[smhd])?\s*$")
_UNIT_KEYS = {"ms": "dom.unit.ms", "s": "dom.unit.s", "m": "dom.unit.m", "h": "dom.unit.h"}
BOOLEANS = frozenset(
    {
        "zimbraPasswordLockoutEnabled",
        "zimbraFeatureMobileSyncEnabled",
        "carbonioPublicFreeBusyAllowed",
    }
)
DURATIONS = frozenset(
    {
        "zimbraPasswordLockoutDuration",
        "zimbraMailMessageLifetime",
        "zimbraMailTrashLifetime",
        "zimbraMailSpamLifetime",
    }
)
# what a duration of 0 means, where the reference says it
ZERO_DURATION = {
    "zimbraPasswordLockoutDuration": "dom.zero.until_admin",
    "zimbraMailTrashLifetime": "dom.zero.keep_all",
    "zimbraMailSpamLifetime": "dom.zero.keep_all",
}
# deprecated quota attributes documented "in bytes"
BYTES = frozenset(
    {
        "zimbraMailQuota",
        "zimbraMailDomainQuota",
        "zimbraDomainAggregateQuota",
        "zimbraAggregateQuotaLastUsage",
    }
)
ENUMS = {"zimbraDomainType": "dom.type", "zimbraGalMode": "dom.gal"}
ENUM_VALUES = {"zimbraDomainType": ("local", "alias"), "zimbraGalMode": ("zimbra", "ldap", "both")}


def size(value: int) -> str:
    return f"{value / GIB:.2f} GB"


def status_text(status: str) -> str:
    return t(f"dom.status.{status}") if status in api.STATUSES else status


def boolean(value: str) -> str:
    upper = value.strip().upper()
    if upper in ("TRUE", "FALSE"):
        return t("report.yes") if upper == "TRUE" else t("report.no")
    return value


def duration(attr: str, value: str) -> str:
    """``30d`` -> "30 days"; 0 in words where the reference gives it a meaning."""
    m = _DURATION.match(value)
    if not m:
        return value
    number, unit = int(m.group(1)), m.group(2) or "s"
    if number == 0 and attr in ZERO_DURATION:
        return t(ZERO_DURATION[attr])
    if unit == "d":
        return t("dom.unit.d", n=number)
    return t(_UNIT_KEYS[unit], n=number)


def quota(value: str) -> str:
    number = as_int(value, -1)
    if number < 0:
        return value
    return t("dom.unlimited") if number == 0 else size(number)


def enum(attr: str, value: str) -> str:
    return t(f"{ENUMS[attr]}.{value}") if value in ENUM_VALUES[attr] else value


def value_text(attr: str, value: str, servers: Mapping[str, str] | None = None) -> str:
    """One attribute value in words (unknown forms are shown as they are)."""
    if attr in BOOLEANS:
        return boolean(value)
    if attr in DURATIONS:
        return duration(attr, value)
    if attr in BYTES:
        return quota(value)
    if attr in ENUMS:
        return enum(attr, value)
    if attr == "zimbraDomainStatus":
        return status_text(value)
    if attr == "zimbraMailHostPool" and servers:
        return servers.get(value, value)
    return value


def setting_rows(domain: api.Domain, view: api.Overview) -> list[tuple[str, str]]:
    """Domain settings in words (class of service ids shown by name)."""
    rows = []
    for attr in api.DOMAIN_SETTINGS:
        values = domain.attrs.get(attr)
        if not values:
            continue
        if attr == "zimbraDomainDefaultCOSId":
            shown = view.cos_name(values[0])
        elif attr == "zimbraDomainCOSMaxAccounts":
            shown = ", ".join(f"{view.cos_name(c)}: {n}" for c, n in domain.cos_max.items())
        elif attr == "zimbraDomainAliasTargetId":
            shown = values[0]
        else:
            shown = ", ".join(value_text(attr, v) for v in values)
        rows.append((t(f"dom.set.{attr}"), shown))
    default = view.effective_default(domain)
    if not domain.default_cos_id and default is not None:
        rows.append(
            (t("dom.set.zimbraDomainDefaultCOSId"), t("dom.server_default", name=default.name))
        )
    if domain.alias_of is not None:
        target = domain.alias_of or "?"
        rows.insert(0, (t("dom.alias_of"), target))
    return rows + deprecated_rows(domain.attrs)


def policy_rows(cos: api.Cos, servers: Mapping[str, str] | None = None) -> list[tuple[str, str]]:
    """Class of service policies in words (server ids by name when ``servers`` is given)."""
    rows = []
    for attr in api.COS_SETTINGS:
        values = cos.attrs.get(attr)
        if not values:
            continue
        key = "dom.pol.zimbraMailHostPool.named" if attr == "zimbraMailHostPool" and servers else ""
        label = t(key) if key else t(f"dom.pol.{attr}")
        rows.append((label, ", ".join(value_text(attr, v, servers) for v in values)))
    return rows + deprecated_rows(cos.attrs)


def deprecated_rows(attrs: Mapping[str, list[str]]) -> list[tuple[str, str]]:
    """Quota attributes deprecated since 26.9 (unified quota), named and marked."""
    return [
        (
            t(f"dom.dep.{attr}"),
            f"{', '.join(value_text(attr, v) for v in attrs[attr])} - {t('dom.deprecated')}",
        )
        for attr in sorted(a for a in attrs if a in api.DEPRECATED)
    ]


def size_text(value: int | None) -> str:
    """Mailbox size of a class of service: "25.00 GB", "unlimited" or "not set"."""
    if value is None:
        return t("dom.size.unknown")
    return t("dom.unlimited") if value == 0 else size(value)


def free_text(limit: api.Limit) -> str:
    """Free seats, or how many accounts are beyond the limit."""
    return t("dom.seats.over", n=limit.over) if limit.over else str(limit.free)
