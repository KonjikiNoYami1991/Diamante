"""Distribution lists (urn:zimbraAdmin): read a list with its members, owners and
attributes; create, delete, aliases and properties. Members are changed with the requests
already used by the accounts module (AddDistributionListMember /
RemoveDistributionListMember). Every request: "domain admin sufficient" (reference 4.36.3).

Only attributes the directory reference lists for the class ``distributionList`` are
edited here (PROPERTY_ATTRS). Others the server returns (e.g. zimbraHideInGal,
zimbraMailStatus) are shown, not changed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from diamante.core.auth import NS_ADMIN, scalar
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_list, attrs_dict, first
from diamante.modules.accounts.api import AttrValue, validate_email

PAGE_SIZE = 500
MEMBERS_PER_REQUEST = 100

# (attribute, kind) - all optional in class distributionList, domain admin modifiable
# except zimbraDistributionListSendShareMessageToNewMembers (no flag, global admins).
PROPERTY_ATTRS: tuple[tuple[str, str], ...] = (
    ("displayName", "text"),
    ("description", "text"),
    ("zimbraNotes", "text"),
    ("zimbraPrefReplyToEnabled", "bool"),
    ("zimbraPrefReplyToDisplay", "text"),
    ("zimbraPrefReplyToAddress", "email"),
    ("zimbraDistributionListSendShareMessageToNewMembers", "bool"),
)
PROPERTY_KIND = dict(PROPERTY_ATTRS)
_SPLIT = re.compile(r"[\s,;]+")
# 'Name <address>' / '"Surname, Name" <address>': the name is dropped, the address kept.
_ANGLE = re.compile(r'(?:"[^"]*"|[^<>,;\n"])*<\s*([^<>\s]+@[^<>\s]+)\s*>')


@dataclass(frozen=True)
class Owner:
    name: str
    id: str
    type: str = ""


@dataclass
class DistList:
    name: str
    id: str
    dynamic: bool = False
    members: list[str] = field(default_factory=list)
    owners: list[Owner] = field(default_factory=list)
    attrs: dict[str, list[str]] = field(default_factory=dict)
    total: int = 0

    def get(self, name: str) -> str | None:
        return first(self.attrs, name)

    @property
    def aliases(self) -> list[str]:
        own = self.name.lower()
        return [a for a in self.attrs.get("zimbraMailAlias", []) if a.lower() != own]

    def is_member(self, address: str) -> bool:
        wanted = address.lower()
        return any(m.lower() == wanted for m in self.members)


def _owners(node: dict[str, Any]) -> list[Owner]:
    out = []
    for group in as_list(node.get("owners")):
        if not isinstance(group, dict):
            continue
        for o in as_list(group.get("owner")):
            if isinstance(o, dict) and o.get("name"):
                out.append(Owner(str(o["name"]), str(o.get("id", "")), str(o.get("type", ""))))
    return out


def _dl_node(resp: dict[str, Any]) -> dict[str, Any]:
    return next((x for x in as_list(resp.get("dl")) if isinstance(x, dict)), {})


def _info(node: dict[str, Any], fallback: str = "") -> DistList:
    return DistList(
        name=str(node.get("name", fallback)),
        id=str(node.get("id", "")),
        dynamic=as_bool(node.get("dynamic", False)),
        members=[str(scalar(m)) for m in as_list(node.get("dlm")) if scalar(m)],
        owners=_owners(node),
        attrs=attrs_dict(node),
    )


def get_list(client: SoapClient, name: str) -> DistList:
    """A list by name: attributes and owners from the first page, every member (paged)."""
    validate_email(name, "list")
    dl: DistList | None = None
    offset = 0
    while True:
        resp = client.call(
            "GetDistributionListRequest",
            NS_ADMIN,
            {"dl": {"by": "name", "_content": name}, "limit": PAGE_SIZE, "offset": offset},
        )
        page = _info(_dl_node(resp), name)
        if dl is None:
            dl = page
        else:
            dl.members += page.members
        total = resp.get("total")
        dl.total = int(scalar(total)) if total is not None else len(dl.members)
        if not as_bool(resp.get("more")) or not page.members:
            dl.total = max(dl.total, len(dl.members))
            return dl
        offset += len(page.members)


def parse_addresses(text: str) -> tuple[list[str], list[str]]:
    """Addresses pasted in any common form (one per line, or separated by commas,
    semicolons or spaces; ``Name <a@example.org>`` too) -> (valid, invalid), each
    without duplicates (case-insensitive), in the order given."""
    text = _ANGLE.sub(lambda m: f" {m.group(1)} ", text)
    valid: dict[str, str] = {}
    invalid: dict[str, str] = {}
    for token in _SPLIT.split(text):
        token = token.strip().strip("\"'()[]<>").rstrip(".")
        if not token:
            continue
        if "@" not in token:
            if not any(c.isalnum() for c in token):
                continue
            invalid.setdefault(token.lower(), token)
            continue
        try:
            address = validate_email(token, "address")
        except ValueError:
            invalid.setdefault(token.lower(), token)
            continue
        valid.setdefault(address.lower(), address)
    return list(valid.values()), list(invalid.values())


# --------------------------------------------------------------------------- writes
def attr_elements(attrs: dict[str, AttrValue]) -> list[dict[str, str]]:
    """{name: value | [values]} -> ``a`` elements, list properties only. An empty value
    removes the attribute (ModifyDistributionList notes)."""
    unknown = [n for n in attrs if n not in PROPERTY_KIND]
    if unknown:
        raise ValueError(f"Not an editable list property: {', '.join(unknown)}")
    out = []
    for name, value in attrs.items():
        values = value if isinstance(value, list) else [value]
        for v in values or [""]:
            out.append({"n": name, "_content": v})
    return out


def create_list(client: SoapClient, name: str, attrs: dict[str, AttrValue]) -> DistList:
    """A static list (CreateDistributionList without ``dynamic``)."""
    body: dict[str, Any] = {"name": validate_email(name, "list")}
    if attrs:
        body["a"] = attr_elements(attrs)
    resp = client.call("CreateDistributionListRequest", NS_ADMIN, body, idempotent=False)
    return _info(_dl_node(resp), name)


def rename_list(client: SoapClient, dl_id: str, new_name: str) -> None:
    """RenameDistributionList: ``id`` and ``newName`` attributes."""
    client.call(
        "RenameDistributionListRequest",
        NS_ADMIN,
        {"id": dl_id, "newName": validate_email(new_name, "list")},
        idempotent=False,
    )


def delete_list(client: SoapClient, dl_id: str) -> None:
    """``cascadeDelete`` is not sent (it is about hab-groups, not used by Diamante)."""
    client.call("DeleteDistributionListRequest", NS_ADMIN, {"id": dl_id}, idempotent=False)


def add_alias(client: SoapClient, dl_id: str, alias: str) -> None:
    client.call(
        "AddDistributionListAliasRequest",
        NS_ADMIN,
        {"id": dl_id, "alias": validate_email(alias, "alias")},
        idempotent=False,
    )


def remove_alias(client: SoapClient, dl_id: str, alias: str) -> None:
    client.call(
        "RemoveDistributionListAliasRequest",
        NS_ADMIN,
        {"id": dl_id, "alias": validate_email(alias, "alias")},
        idempotent=False,
    )


def modify_list(client: SoapClient, dl_id: str, attrs: dict[str, AttrValue]) -> None:
    """ModifyDistributionList; an empty value removes the attribute."""
    if not attrs:
        raise ValueError("Nothing to modify.")
    client.call(
        "ModifyDistributionListRequest",
        NS_ADMIN,
        {"id": dl_id, "a": attr_elements(attrs)},
        idempotent=False,
    )
