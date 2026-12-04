"""Account calls (urn:zimbraAdmin), verified on the Carbonio SOAP API reference (v4.36.3):
GetAccount, GetAccountMembership, GetAllCos, CreateAccount, ModifyAccount,
AddAccountAlias, RemoveAccountAlias, AddDistributionListMember,
RemoveDistributionListMember, SetPassword, GetDistributionList.

Attribute names come from the official "Carbonio Directory Attributes" table.
Write calls are never used directly by a UI: they run inside planned steps
(``diamante.modules.accounts.plans``) that go through ``diamante.core.writes``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from diamante.core.auth import NS_ADMIN, scalar
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_list, attrs_dict, first

# zimbraAccountStatus enum (attribute table).
STATUSES = ("active", "locked", "closed", "maintenance", "lockout", "pending")

# Attributes read for an account card and for offboarding plans.
ACCOUNT_ATTRS = (
    "displayName",
    "givenName",
    "sn",
    "description",
    "zimbraNotes",
    "zimbraAccountStatus",
    "zimbraMailAlias",
    "zimbraCOSId",
    "zimbraMailHost",
    "zimbraHideInGal",
    "zimbraPrefMailForwardingAddress",
    "zimbraMailForwardingAddress",
    "zimbraPrefMailLocalDeliveryDisabled",
    "zimbraPrefOutOfOfficeReplyEnabled",
    "zimbraPrefOutOfOfficeReply",
    "zimbraPrefOutOfOfficeExternalReplyEnabled",
    "zimbraPrefOutOfOfficeExternalReply",
    "zimbraPasswordMustChange",
    "zimbraLastLogonTimestamp",
    "zimbraCreateTimestamp",
)

# The only attributes Diamante changes with ModifyAccount (all present in the attribute
# table; most are flagged domainAdminModifiable). Anything else is refused.
EDITABLE_ATTRS = frozenset(
    {
        "displayName",
        "givenName",
        "sn",
        "description",
        "zimbraNotes",
        "zimbraAccountStatus",
        "zimbraCOSId",
        "zimbraHideInGal",
        "zimbraPrefMailForwardingAddress",
        "zimbraMailForwardingAddress",
        "zimbraPrefMailLocalDeliveryDisabled",
        "zimbraPrefOutOfOfficeReplyEnabled",
        "zimbraPrefOutOfOfficeReply",
        "zimbraPasswordMustChange",
    }
)

_EMAIL = re.compile(r"^[^@\s,;<>\"]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")

AttrValue = str | list[str]


def validate_email(value: str, what: str = "address") -> str:
    value = value.strip()
    if not _EMAIL.match(value):
        raise ValueError(f"Invalid {what}: {value!r}")
    return value


@dataclass(frozen=True)
class Account:
    name: str
    id: str
    attrs: dict[str, list[str]]

    def get(self, name: str) -> str | None:
        return first(self.attrs, name)

    def values(self, name: str) -> list[str]:
        return list(self.attrs.get(name, []))

    @property
    def status(self) -> str:
        return self.get("zimbraAccountStatus") or ""

    @property
    def aliases(self) -> list[str]:
        return [a for a in self.values("zimbraMailAlias") if a.lower() != self.name.lower()]

    @property
    def addresses(self) -> set[str]:
        return {self.name.lower(), *(a.lower() for a in self.aliases)}


@dataclass(frozen=True)
class Membership:
    name: str
    id: str
    via: str  # empty when the account is a direct member
    dynamic: bool

    @property
    def direct(self) -> bool:
        return not self.via


@dataclass(frozen=True)
class Cos:
    id: str
    name: str
    default: bool = False


@dataclass(frozen=True)
class DistributionListRef:
    name: str
    id: str
    members: list[str] = field(default_factory=list)


def attr_list(attrs: dict[str, AttrValue]) -> list[dict[str, str]]:
    """{name: value | [values]} -> ``a`` elements. An empty value removes the attribute."""
    out = []
    for name, value in attrs.items():
        if name not in EDITABLE_ATTRS:
            raise ValueError(f"Attribute not editable with Diamante: {name}")
        values = value if isinstance(value, list) else [value]
        for v in values or [""]:
            out.append({"n": name, "_content": v})
    return out


def _account(node: Any) -> Account:
    node = next((x for x in as_list(node) if isinstance(x, dict)), {})
    return Account(
        name=str(node.get("name", "")), id=str(node.get("id", "")), attrs=attrs_dict(node)
    )


# --------------------------------------------------------------------------- reads
def get_account(client: SoapClient, name: str, attrs: tuple[str, ...] = ACCOUNT_ATTRS) -> Account:
    resp = client.call(
        "GetAccountRequest",
        NS_ADMIN,
        {
            "applyCos": 0,
            "attrs": ",".join(attrs),
            "account": {"by": "name", "_content": validate_email(name, "account")},
        },
    )
    return _account(resp.get("account"))


def account_membership(client: SoapClient, name: str) -> list[Membership]:
    resp = client.call(
        "GetAccountMembershipRequest", NS_ADMIN, {"account": {"by": "name", "_content": name}}
    )
    return sorted(
        (
            Membership(
                name=str(d.get("name", "")),
                id=str(d.get("id", "")),
                via=str(d.get("via") or ""),
                dynamic=as_bool(d.get("dynamic")),
            )
            for d in as_list(resp.get("dl"))
            if isinstance(d, dict)
        ),
        key=lambda m: m.name,
    )


def all_cos(client: SoapClient) -> list[Cos]:
    resp = client.call("GetAllCosRequest", NS_ADMIN)
    return sorted(
        (
            Cos(
                id=str(c.get("id", "")),
                name=str(c.get("name", "")),
                default=as_bool(c.get("isDefaultCos")),
            )
            for c in as_list(resp.get("cos"))
            if isinstance(c, dict)
        ),
        key=lambda c: c.name,
    )


def get_distribution_list(client: SoapClient, name: str) -> DistributionListRef:
    """Id and members of a list by name (GetDistributionList, paged)."""
    members: list[str] = []
    offset, dl_id, dl_name = 0, "", name
    while True:
        resp = client.call(
            "GetDistributionListRequest",
            NS_ADMIN,
            {"dl": {"by": "name", "_content": name}, "limit": 500, "offset": offset},
        )
        node = next((x for x in as_list(resp.get("dl")) if isinstance(x, dict)), {})
        dl_id, dl_name = str(node.get("id", dl_id)), str(node.get("name", dl_name))
        page = [str(scalar(m)) for m in as_list(node.get("dlm")) if scalar(m)]
        members += page
        if not as_bool(resp.get("more")) or not page:
            return DistributionListRef(name=dl_name, id=dl_id, members=members)
        offset += len(page)


# --------------------------------------------------------------------------- writes
def create_account(
    client: SoapClient, name: str, password: str | None, attrs: dict[str, AttrValue]
) -> Account:
    body: dict[str, Any] = {"name": validate_email(name, "account"), "a": attr_list(attrs)}
    if password:
        body["password"] = password
    return _account(
        client.call("CreateAccountRequest", NS_ADMIN, body, idempotent=False).get("account")
    )


def modify_account(client: SoapClient, account_id: str, attrs: dict[str, AttrValue]) -> None:
    if not attrs:
        raise ValueError("Nothing to modify.")
    client.call(
        "ModifyAccountRequest",
        NS_ADMIN,
        {"id": account_id, "a": attr_list(attrs)},
        idempotent=False,
    )


def add_alias(client: SoapClient, account_id: str, alias: str) -> None:
    client.call(
        "AddAccountAliasRequest",
        NS_ADMIN,
        {"id": account_id, "alias": validate_email(alias, "alias")},
        idempotent=False,
    )


def remove_alias(client: SoapClient, account_id: str, alias: str) -> None:
    client.call(
        "RemoveAccountAliasRequest",
        NS_ADMIN,
        {"id": account_id, "alias": validate_email(alias, "alias")},
        idempotent=False,
    )


def add_dl_members(client: SoapClient, dl_id: str, members: list[str]) -> None:
    client.call(
        "AddDistributionListMemberRequest",
        NS_ADMIN,
        {"id": dl_id, "dlm": [{"_content": validate_email(m, "member")} for m in members]},
        idempotent=False,
    )


def remove_dl_members(client: SoapClient, dl_id: str, members: list[str]) -> None:
    client.call(
        "RemoveDistributionListMemberRequest",
        NS_ADMIN,
        {"id": dl_id, "dlm": [{"_content": m} for m in members]},
        idempotent=False,
    )


def set_password(client: SoapClient, account_id: str, new_password: str) -> str | None:
    """Returns the server's policy message, if any (the password is set anyway)."""
    resp = client.call(
        "SetPasswordRequest",
        NS_ADMIN,
        {"id": account_id, "newPassword": new_password},
        idempotent=False,
    )
    message = scalar(resp.get("message"))
    return str(message) if message else None
