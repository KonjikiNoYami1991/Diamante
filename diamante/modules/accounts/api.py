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
from diamante.core.i18n import tr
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
    "zimbraPrefOutOfOfficeFromDate",
    "zimbraPrefOutOfOfficeUntilDate",
    "zimbraPasswordMustChange",
    "zimbraLastLogonTimestamp",
    "zimbraCreateTimestamp",
    "zimbraPasswordLockoutFailureTime",
    "zimbraPasswordLockoutLockedTime",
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
        "zimbraPrefOutOfOfficeFromDate",
        "zimbraPrefOutOfOfficeUntilDate",
        # Not flagged domainAdminModifiable: a domain admin may be refused.
        "zimbraPrefOutOfOfficeExternalReplyEnabled",
        "zimbraPrefOutOfOfficeExternalReply",
        "zimbraPasswordMustChange",
        # Cleared when an account locked out by failed logins is unlocked (17g); both
        # domainAdminModifiable. Never set to a value by Diamante.
        "zimbraPasswordLockoutFailureTime",
        "zimbraPasswordLockoutLockedTime",
    }
)

_EMAIL = re.compile(r"^[^@\s,;<>\"]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")

AttrValue = str | list[str]


# What an address can be, as named in the error (translated by ``tr``).
ADDRESS_OF = (
    "address",
    "account",
    "list",
    "resource",
    "alias",
    "member",
    "delegate",
    "grantee",
    "mailbox",
    "domain",
)


def validate_email(value: str, what: str = "address") -> str:
    value = value.strip()
    if not _EMAIL.match(value):
        raise ValueError(tr("Invalid {what}: {value!r}", what=tr(what), value=value))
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


def _feature_names() -> frozenset[str]:
    """Features and preferences of the catalogue (account card, Features tab)."""
    from diamante.modules.accounts import features

    return features.names()


def attr_list(attrs: dict[str, AttrValue]) -> list[dict[str, str]]:
    """{name: value | [values]} -> ``a`` elements. An empty value removes the attribute."""
    out = []
    for name, value in attrs.items():
        if name not in EDITABLE_ATTRS and name not in _feature_names():
            raise ValueError(tr("Attribute not editable with Diamante: {name}", name=name))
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
    client: SoapClient,
    name: str,
    password: str | None,
    attrs: dict[str, AttrValue],
    *,
    extra: list[dict[str, str]] | None = None,
) -> Account:
    """``extra``: ``a`` elements already checked by the caller (onboarding templates
    follow the Bulk attribute rules, not the short list of :data:`EDITABLE_ATTRS`)."""
    body: dict[str, Any] = {
        "name": validate_email(name, "account"),
        "a": attr_list(attrs) + list(extra or []),
    }
    if password:
        body["password"] = password
    return _account(
        client.call("CreateAccountRequest", NS_ADMIN, body, idempotent=False).get("account")
    )


def modify_account(client: SoapClient, account_id: str, attrs: dict[str, AttrValue]) -> None:
    if not attrs:
        raise ValueError(tr("Nothing to modify."))
    client.call(
        "ModifyAccountRequest",
        NS_ADMIN,
        {"id": account_id, "a": attr_list(attrs)},
        idempotent=False,
    )


def rename_account(client: SoapClient, account_id: str, new_name: str) -> None:
    """RenameAccount (domain admin access is enough; aliases are kept)."""
    client.call(
        "RenameAccountRequest",
        NS_ADMIN,
        {"id": account_id, "newName": validate_email(new_name, "account")},
        idempotent=False,
    )


def delete_account(client: SoapClient, account_id: str) -> None:
    """DeleteAccount: the account and, on its home server, its mailbox. Cannot be undone."""
    client.call("DeleteAccountRequest", NS_ADMIN, {"id": account_id}, idempotent=False)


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


# --------------------------------------------------------------------------- send rights
# Right names used by Zimbra, from which Carbonio derives. The 4.36.3 reference does not
# list system right names (GrantRight: "a system defined right name"): open point 22,
# not yet verified on a real server.
SEND_RIGHTS = ("sendAs", "sendOnBehalfOf")


@dataclass(frozen=True)
class SendGrant:
    grantee: str
    grantee_type: str  # usr, grp, ...
    right: str
    deny: bool = False


def send_grants(client: SoapClient, account: str) -> list[SendGrant]:
    """Who may send as / on behalf of ``account`` (GetGrants on the account target)."""
    resp = client.call(
        "GetGrantsRequest",
        NS_ADMIN,
        {"target": {"type": "account", "by": "name", "_content": account}},
    )
    out = []
    for g in as_list(resp.get("grant")):
        if not isinstance(g, dict):
            continue
        grantee = next((x for x in as_list(g.get("grantee")) if isinstance(x, dict)), {})
        right_node = next((x for x in as_list(g.get("right")) if isinstance(x, dict)), {})
        right = str(scalar(right_node) or "")
        if right not in SEND_RIGHTS:
            continue
        out.append(
            SendGrant(
                grantee=str(grantee.get("name", "")),
                grantee_type=str(grantee.get("type", "")),
                right=right,
                deny=as_bool(right_node.get("deny")),
            )
        )
    return sorted(out, key=lambda g: (g.grantee.lower(), g.right))


def _right_body(
    account: str, grantee: str, grantee_type: str, right: str, deny: bool = False
) -> dict[str, Any]:
    if right not in SEND_RIGHTS:
        raise ValueError(tr("Right not managed by Diamante: {right}", right=right))
    right_node: dict[str, Any] = {"_content": right}
    if deny:
        right_node["deny"] = 1
    return {
        "target": {"type": "account", "by": "name", "_content": account},
        "grantee": {
            "type": grantee_type,
            "by": "name",
            "_content": validate_email(grantee, "delegate"),
        },
        "right": right_node,
    }


def grant_send_right(
    client: SoapClient, account: str, grantee: str, right: str, grantee_type: str = "usr"
) -> None:
    client.call(
        "GrantRightRequest",
        NS_ADMIN,
        _right_body(account, grantee, grantee_type, right),
        idempotent=False,
    )


def revoke_send_right(
    client: SoapClient,
    account: str,
    grantee: str,
    right: str,
    grantee_type: str = "usr",
    *,
    deny: bool = False,
) -> None:
    """Remove a grant; a deny grant is removed with ``deny=1`` as it was granted."""
    client.call(
        "RevokeRightRequest",
        NS_ADMIN,
        _right_body(account, grantee, grantee_type, right, deny),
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
