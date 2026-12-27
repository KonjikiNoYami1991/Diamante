"""Administrators (urn:zimbraAdmin, API reference 4.36.3).

- ``GetAllAdminAccounts`` (``applyCos`` 0): every account that administers something.
  ``zimbraIsAdminAccount`` TRUE = global administrator; ``zimbraIsDelegatedAdminAccount``
  TRUE = delegated administrator (what it may do comes from rights and groups, which
  this page does not change: the official guide documents delegation for the
  ``carbonio`` command line only).
- ``ModifyAccount`` with ``zimbraIsAdminAccount`` TRUE / FALSE: give or take away
  global administration. Only this module sends that attribute.

Not yet verified on a real server."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from diamante.core.auth import NS_ADMIN
from diamante.core.soap import SoapClient
from diamante.core.values import as_list, attrs_dict, first, parse_gentime

GLOBAL_ATTR = "zimbraIsAdminAccount"
DELEGATED_ATTR = "zimbraIsDelegatedAdminAccount"


@dataclass(frozen=True)
class Admin:
    name: str
    id: str
    display: str = ""
    is_global: bool = False
    is_delegated: bool = False
    status: str = ""
    last_logon: datetime | None = None


def list_admins(client: SoapClient) -> list[Admin]:
    resp = client.call("GetAllAdminAccountsRequest", NS_ADMIN, {"applyCos": 0})
    out = []
    for node in as_list(resp.get("account")):
        if not isinstance(node, dict):
            continue
        attrs = attrs_dict(node)
        out.append(
            Admin(
                name=str(node.get("name", "")),
                id=str(node.get("id", "")),
                display=first(attrs, "displayName") or "",
                is_global=(first(attrs, GLOBAL_ATTR) or "").upper() == "TRUE",
                is_delegated=(first(attrs, DELEGATED_ATTR) or "").upper() == "TRUE",
                status=first(attrs, "zimbraAccountStatus") or "",
                last_logon=parse_gentime(first(attrs, "zimbraLastLogonTimestamp")),
            )
        )
    return sorted(out, key=lambda a: (not a.is_global, a.name))


def set_global_admin(client: SoapClient, account_id: str, on: bool) -> None:
    client.call(
        "ModifyAccountRequest",
        NS_ADMIN,
        {"id": account_id, "a": [{"n": GLOBAL_ATTR, "_content": "TRUE" if on else "FALSE"}]},
        idempotent=False,
    )
