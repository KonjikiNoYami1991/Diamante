"""Read-only directory calls used by the audit reports.

Requests and attributes verified on the Carbonio SOAP API reference (urn:zimbraAdmin,
v4.36.3): SearchDirectory, GetGrants, GetShareInfo, GetAllDistributionLists,
GetDistributionList, GetAllDomains. Account attribute names come from the official
"Carbonio Directory Attributes" table (zimbraLastLogonTimestamp, zimbraAccountStatus,
zimbraIsAdminAccount, zimbraIsDelegatedAdminAccount, zimbraCreateTimestamp, displayName,
zimbraPrefMailForwardingAddress, zimbraMailForwardingAddress, zimbraHideInGal).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from diamante.core.auth import NS_ADMIN, scalar
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_int, as_list, attrs_dict

PAGE_SIZE = 500

ACCOUNT_ATTRS = (
    "displayName",
    "zimbraAccountStatus",
    "zimbraLastLogonTimestamp",
    "zimbraCreateTimestamp",
    "zimbraIsAdminAccount",
    "zimbraIsDelegatedAdminAccount",
    "zimbraPrefMailForwardingAddress",
    "zimbraMailForwardingAddress",
    "zimbraHideInGal",
)


@dataclass(frozen=True)
class DirAccount:
    name: str
    id: str
    attrs: dict[str, list[str]]


@dataclass(frozen=True)
class Grant:
    target_type: str
    target_name: str
    grantee_type: str
    grantee_name: str
    right: str
    deny: bool
    can_delegate: bool


@dataclass(frozen=True)
class Share:
    owner: str
    folder_path: str
    view: str
    rights: str
    grantee_type: str
    grantee_name: str
    grantee_display: str
    mounted: bool
    folder_id: str = ""
    grantee_id: str = ""


@dataclass(frozen=True)
class DistributionList:
    name: str
    id: str
    dynamic: bool
    members: list[str] = field(default_factory=list)
    owners: list[str] = field(default_factory=list)


def search_accounts(
    client: SoapClient,
    *,
    domain: str | None = None,
    query: str | None = None,
    attrs: tuple[str, ...] = ACCOUNT_ATTRS,
    apply_cos: bool = False,
) -> Iterator[DirAccount]:
    """All accounts (optionally of one domain / matching an LDAP filter), paged.

    ``apply_cos`` also returns the values inherited from the class of service.
    """
    offset = 0
    while True:
        req: dict[str, Any] = {
            "types": "accounts",
            "attrs": ",".join(attrs),
            "limit": PAGE_SIZE,
            "offset": offset,
            "applyCos": 1 if apply_cos else 0,
        }
        if domain:
            req["domain"] = domain
        if query:
            req["query"] = query
        resp = client.call("SearchDirectoryRequest", NS_ADMIN, req)
        items = [a for a in as_list(resp.get("account")) if isinstance(a, dict)]
        for item in items:
            yield DirAccount(
                name=str(item.get("name", "")), id=str(item.get("id", "")), attrs=attrs_dict(item)
            )
        if not as_bool(resp.get("more")) or not items:
            return
        offset += len(items)


def count_accounts(client: SoapClient, *, domain: str | None = None) -> int:
    req: dict[str, Any] = {"types": "accounts", "countOnly": 1}
    if domain:
        req["domain"] = domain
    resp = client.call("SearchDirectoryRequest", NS_ADMIN, req)
    return as_int(resp.get("num"), as_int(resp.get("searchTotal")))


def _node(value: Any) -> dict[str, Any]:
    node = as_list(value)
    return node[0] if node and isinstance(node[0], dict) else {}


def _grants(resp: dict[str, Any]) -> list[Grant]:
    grants = []
    for g in as_list(resp.get("grant")):
        if not isinstance(g, dict):
            continue
        target, grantee, right = (
            _node(g.get("target")),
            _node(g.get("grantee")),
            _node(g.get("right")),
        )
        grants.append(
            Grant(
                target_type=str(target.get("type", "")),
                target_name=str(target.get("name", "")),
                grantee_type=str(grantee.get("type", "")),
                grantee_name=str(grantee.get("name", "")),
                right=str(scalar(right) or ""),
                deny=as_bool(right.get("deny")),
                can_delegate=as_bool(right.get("canDelegate")),
            )
        )
    return grants


def grants_for_grantee(client: SoapClient, name: str, grantee_type: str = "usr") -> list[Grant]:
    """Grants held by an account (including those via its groups: ``all=1``)."""
    resp = client.call(
        "GetGrantsRequest",
        NS_ADMIN,
        {"grantee": {"type": grantee_type, "by": "name", "all": 1, "_content": name}},
    )
    return _grants(resp)


def grants_on_target(client: SoapClient, target_type: str, name: str) -> list[Grant]:
    resp = client.call(
        "GetGrantsRequest",
        NS_ADMIN,
        {"target": {"type": target_type, "by": "name", "_content": name}},
    )
    return _grants(resp)


def shares_of(client: SoapClient, owner: str) -> list[Share]:
    """Folders shared by ``owner`` (the server walks every folder of the mailbox)."""
    resp = client.call(
        "GetShareInfoRequest", NS_ADMIN, {"owner": {"by": "name", "_content": owner}}
    )
    return [
        Share(
            owner=str(s.get("ownerEmail") or owner),
            folder_path=str(s.get("folderPath", "")),
            view=str(s.get("view", "")),
            rights=str(s.get("rights", "")),
            grantee_type=str(s.get("granteeType", "")),
            grantee_name=str(s.get("granteeName", "")),
            grantee_display=str(s.get("granteeDisplayName", "")),
            mounted=s.get("mid") is not None,
            folder_id=str(s.get("folderId", "")),
            grantee_id=str(s.get("granteeId", "")),
        )
        for s in as_list(resp.get("share"))
        if isinstance(s, dict)
    ]


def _dl_owners(item: dict[str, Any]) -> list[str]:
    owners = []
    for group in as_list(item.get("owners")):
        if isinstance(group, dict):
            owners += [
                str(o.get("name", "")) for o in as_list(group.get("owner")) if isinstance(o, dict)
            ]
    return owners


def distribution_lists(client: SoapClient, *, domain: str | None = None) -> list[DistributionList]:
    req: dict[str, Any] = {}
    if domain:
        req["domain"] = {"by": "name", "_content": domain}
    resp = client.call("GetAllDistributionListsRequest", NS_ADMIN, req)
    return sorted(
        (
            DistributionList(
                name=str(d.get("name", "")),
                id=str(d.get("id", "")),
                dynamic=as_bool(d.get("dynamic")),
                owners=_dl_owners(d),
            )
            for d in as_list(resp.get("dl"))
            if isinstance(d, dict)
        ),
        key=lambda d: d.name,
    )


def dl_members(client: SoapClient, dl_id: str) -> list[str]:
    members: list[str] = []
    offset = 0
    while True:
        resp = client.call(
            "GetDistributionListRequest",
            NS_ADMIN,
            {"dl": {"by": "id", "_content": dl_id}, "limit": PAGE_SIZE, "offset": offset},
        )
        node = _node(resp.get("dl"))
        page = [str(scalar(m)) for m in as_list(node.get("dlm")) if scalar(m)]
        members += page
        if not as_bool(resp.get("more")) or not page:
            return members
        offset += len(page)
