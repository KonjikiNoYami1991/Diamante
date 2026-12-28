"""Calls used by bulk operations, verified on the Carbonio SOAP API reference (v4.36.3).

urn:zimbraAdmin: GetAccount (``applyCos`` 0 = only the account's own values), GetCos,
ModifyAccount / ModifyCos / ModifyDistributionList (``a`` elements; "an empty attribute
value removes the specified attr"), GetShareInfo (``folderId``, ``granteeId``).
urn:zimbraMail, in a session acting as the mailbox owner: GetFolder (``folder@path``,
``acl/grant``) and FolderAction ``op="grant"`` (``grant@perm``, ``gt``, ``d``) /
``op="!grant"`` (``zid``).

Every attribute written is checked against :mod:`diamante.modules.bulk.rules`.
Write calls run only inside planned steps (``diamante.core.writes``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from diamante.core.auth import NS_ADMIN, NS_MAIL
from diamante.core.i18n import tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_list, attrs_dict
from diamante.modules.accounts.api import validate_email
from diamante.modules.bulk.rules import check_writable

AttrValues = dict[str, list[str]]
CALENDAR_GRANTEE_TYPES = frozenset({"usr", "grp", "dom", "all", "pub", "cos", "guest"})


def attr_elements(attrs: AttrValues, *, kind: str, copying: bool = False) -> list[dict[str, str]]:
    """{name: [values]} -> ``a`` elements; ``[]`` removes the attribute."""
    out = []
    for name, values in attrs.items():
        check_writable(name, kind=kind, copying=copying)
        for v in values or [""]:
            out.append({"n": name, "_content": v})
    return out


@dataclass(frozen=True)
class DirObject:
    kind: str  # account | cos | dl
    name: str
    id: str
    attrs: AttrValues


def _first(resp: dict[str, Any], key: str) -> dict[str, Any]:
    return next((x for x in as_list(resp.get(key)) if isinstance(x, dict)), {})


def get_account_own(client: SoapClient, name: str) -> DirObject:
    """Every attribute set on the account itself (no value inherited from the COS)."""
    resp = client.call(
        "GetAccountRequest",
        NS_ADMIN,
        {"applyCos": 0, "account": {"by": "name", "_content": validate_email(name, "account")}},
    )
    node = _first(resp, "account")
    return DirObject(
        "account", str(node.get("name", name)), str(node.get("id", "")), attrs_dict(node)
    )


def get_cos(client: SoapClient, name: str) -> DirObject:
    resp = client.call("GetCosRequest", NS_ADMIN, {"cos": {"by": "name", "_content": name}})
    node = _first(resp, "cos")
    return DirObject("cos", str(node.get("name", name)), str(node.get("id", "")), attrs_dict(node))


def get_dl(client: SoapClient, name: str) -> DirObject:
    resp = client.call(
        "GetDistributionListRequest",
        NS_ADMIN,
        {"dl": {"by": "name", "_content": name}, "limit": 1},
    )
    node = _first(resp, "dl")
    return DirObject("dl", str(node.get("name", name)), str(node.get("id", "")), attrs_dict(node))


def modify_account(
    client: SoapClient, account_id: str, attrs: AttrValues, *, copying: bool
) -> None:
    client.call(
        "ModifyAccountRequest",
        NS_ADMIN,
        {"id": account_id, "a": attr_elements(attrs, kind="account", copying=copying)},
        idempotent=False,
    )


def modify_cos(client: SoapClient, cos_id: str, attrs: AttrValues) -> None:
    client.call(
        "ModifyCosRequest",
        NS_ADMIN,
        {"id": {"_content": cos_id}, "a": attr_elements(attrs, kind="cos", copying=True)},
        idempotent=False,
    )


def modify_dl(client: SoapClient, dl_id: str, attrs: AttrValues) -> None:
    client.call(
        "ModifyDistributionListRequest",
        NS_ADMIN,
        {"id": dl_id, "a": attr_elements(attrs, kind="dl", copying=True)},
        idempotent=False,
    )


# --------------------------------------------------------------------------- calendars
def folder_by_path(session: SoapClient, path: str) -> tuple[str, list[dict[str, str]]]:
    """Id and ACL grants of the folder at ``path`` (a session acting as the owner)."""
    resp = session.call("GetFolderRequest", NS_MAIL, {"folder": {"path": path}})
    node = _first(resp, "folder")
    if not node.get("id"):
        raise ValueError(tr("Folder not found: {path}", path=path))
    grants = []
    for acl in as_list(node.get("acl")):
        if isinstance(acl, dict):
            grants += [
                {k: str(v) for k, v in g.items()}
                for g in as_list(acl.get("grant"))
                if isinstance(g, dict)
            ]
    return str(node["id"]), grants


def grant_folder(
    session: SoapClient, folder_id: str, grantee_type: str, grantee: str, perm: str
) -> None:
    if grantee_type not in CALENDAR_GRANTEE_TYPES:
        raise ValueError(
            tr("Grantee type not supported: {grantee_type}", grantee_type=grantee_type)
        )
    grant: dict[str, str] = {"perm": perm, "gt": grantee_type}
    if grantee_type not in ("all", "pub"):
        grant["d"] = grantee
    session.call(
        "FolderActionRequest",
        NS_MAIL,
        {"action": {"op": "grant", "id": folder_id, "grant": grant}},
        idempotent=False,
    )


def revoke_folder(session: SoapClient, folder_id: str, grantee_id: str) -> None:
    session.call(
        "FolderActionRequest",
        NS_MAIL,
        {"action": {"op": "!grant", "id": folder_id, "zid": grantee_id}},
        idempotent=False,
    )


def create_account(
    client: SoapClient,
    name: str,
    password: str | None,
    attrs: AttrValues,
    *,
    copying: bool = True,
) -> None:
    body: dict[str, Any] = {
        "name": validate_email(name, "account"),
        "a": attr_elements(attrs, kind="account", copying=copying),
    }
    if password:
        body["password"] = password
    client.call("CreateAccountRequest", NS_ADMIN, body, idempotent=False)
