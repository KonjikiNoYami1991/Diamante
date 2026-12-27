"""Account attributes in words, for the account card and ``diamante account show`` (no
Qt here). Raw values (attribute names, ids, TRUE/FALSE, generalized times) stay only in
the "All attributes" tab and in ``--json``.

Value forms follow what the rest of Diamante already reads from these attributes:
``zimbraAccountStatus`` is one of the account states, ``zimbraCOSId`` a class of service
id, the ``...Enabled`` / ``...Disabled`` / ``zimbraHideInGal`` /
``zimbraPasswordMustChange`` flags are TRUE/FALSE, and the timestamps (creation, last
login, automatic reply dates, failed logins, lockout) are LDAP generalized time. A value
in any other form is shown as it is.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from diamante.core.i18n import t
from diamante.core.redact import shown_attr
from diamante.core.values import parse_gentime
from diamante.modules.accounts import api

BOOLEANS = frozenset(
    {
        "zimbraHideInGal",
        "zimbraPrefMailLocalDeliveryDisabled",
        "zimbraPrefOutOfOfficeReplyEnabled",
        "zimbraPrefOutOfOfficeExternalReplyEnabled",
        "zimbraPasswordMustChange",
    }
)
TIMES = frozenset(
    {
        "zimbraPrefOutOfOfficeFromDate",
        "zimbraPrefOutOfOfficeUntilDate",
        "zimbraLastLogonTimestamp",
        "zimbraCreateTimestamp",
        "zimbraPasswordLockoutFailureTime",
        "zimbraPasswordLockoutLockedTime",
    }
)
STATES = ("active", "locked", "closed", "maintenance", "lockout", "pending")


def label(attr: str) -> str:
    """The name of an account attribute in words."""
    if attr == "zimbraLastLogonTimestamp":
        return t("account.login.last")
    return t(f"account.attr.{attr}")


def when(value: str) -> str:
    """Generalized time -> local "YYYY-MM-DD HH:MM" (other forms as they are)."""
    moment = parse_gentime(value)
    return f"{moment.astimezone():%Y-%m-%d %H:%M}" if moment else value


def boolean(value: str) -> str:
    upper = value.strip().upper()
    if upper in ("TRUE", "FALSE"):
        return t("report.yes") if upper == "TRUE" else t("report.no")
    return value


def value_text(attr: str, value: str, cos_names: Mapping[str, str] | None = None) -> str:
    """One attribute value in words."""
    if attr == "zimbraAccountStatus":
        return t(f"account.state.{value}") if value in STATES else value
    if attr == "zimbraCOSId":
        return (cos_names or {}).get(value, value)
    if attr in BOOLEANS:
        return boolean(value)
    if attr in TIMES:
        return when(value)
    return value


def rows(
    account: api.Account,
    cos_names: Mapping[str, str] | None = None,
    attrs: Iterable[str] = api.ACCOUNT_ATTRS,
    *,
    missing: str | None = None,
) -> list[tuple[str, str]]:
    """Labelled rows in words; attributes without a value are left out, or shown as
    ``missing`` when it is given. Aliases have their own tab and line."""
    result = []
    for attr in attrs:
        if attr == "zimbraMailAlias":
            continue
        values = account.values(attr)
        if not values and missing is None:
            continue
        shown = ", ".join(value_text(attr, v, cos_names) for v in values)
        result.append((label(attr), shown or (missing or "")))
    return result


def all_rows(account: api.Account) -> list[tuple[str, str]]:
    """Every attribute read, raw, sorted by name (the "All attributes" tab)."""
    return [("ID", account.id)] + [(k, shown_attr(k, v)) for k, v in sorted(account.attrs.items())]


def label_any(attr: str, kind: str = "account") -> str:
    """The name of an attribute of an account, list or class of service in words; the
    attribute name itself when Diamante has no label for it (e.g. in bulk operations,
    which may copy any attribute)."""
    keys = {"dl": ("dl.prop.",), "cos": ("dom.pol.",)}.get(kind, ())
    for prefix in (*keys, "account.attr.", "feat."):
        shown = t(f"{prefix}{attr}")
        if shown != f"{prefix}{attr}":
            return shown
    return label(attr) if attr == "zimbraLastLogonTimestamp" else attr


def value_any(attr: str, value: str, kind: str = "account") -> str:
    """A value in words: account attributes by their meaning, TRUE/FALSE as Yes/No."""
    shown = value_text(attr, value) if kind == "account" else value
    if shown == value and attr.startswith(("zimbraFeature", "zimbraPref", "carbonio")):
        from diamante.modules.accounts import features  # catalogue: enum values in words

        feature = next((f for f in features.catalog() if f.name == attr), None)
        if feature is not None:
            return features.value_words(feature, value)
    return boolean(shown) if shown == value else shown
