"""Read the objects to compare (read-only admin calls) and run a comparison.

Requests verified on the Carbonio SOAP API reference (urn:zimbraAdmin, v4.36.3):
GetAccount (``applyCos`` 1 = values inherited from the COS too, 0 = only those set on
the account; no ``attrs`` = every attribute), GetAccountMembership, GetAllCos, GetCos
(``a@pd``: value suppressed for permission reasons) and GetDistributionList (members
paged with ``limit``/``offset``/``more``, ``owners/owner``, ``a``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from diamante.core.auth import NS_ADMIN, scalar
from diamante.core.profiles import Profile
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_list
from diamante.modules.accounts.api import account_membership, all_cos
from diamante.modules.compare.diff import SECTION_ATTRS, Comparison, Entity, compare, mask_secrets

KINDS = ("account", "cos", "dl")
PAGE_SIZE = 500
COS_ATTR = "zimbraCOSId"
SUPPRESSED = "(permission denied)"

# Identity and bookkeeping attributes: different on every object by definition, so they
# are hidden unless asked for (names ending in "Timestamp" are hidden with them).
IDENTITY_ATTRS = frozenset(
    {
        "objectClass",
        "zimbraId",
        "uid",
        "cn",
        "mail",
        "sn",
        "givenName",
        "displayName",
        "initials",
        "zimbraMailDeliveryAddress",
        "zimbraMailAlias",  # shown as its own section
        "zimbraPrefFromAddress",
        "zimbraPrefFromDisplay",
        "zimbraPrefIdentityName",
        "zimbraPrefReplyToAddress",
        "zimbraPrefReplyToDisplay",
        "zimbraPasswordModifiedTime",
        "zimbraAuthTokenValidityValue",
        "zimbraMailCanonicalAddress",
    }
)
HIDDEN_BY_KIND: dict[str, frozenset[str]] = {
    "account": IDENTITY_ATTRS,
    "cos": frozenset({"objectClass", "zimbraId", "cn", "description"}),
    # A list's members come back as zimbraMailForwardingAddress too: shown as "members".
    "dl": IDENTITY_ATTRS | {"zimbraMailForwardingAddress"},
}


@dataclass(frozen=True)
class Target:
    profile: Profile
    name: str


@dataclass(frozen=True)
class Options:
    effective: bool = True  # accounts: include values inherited from the COS
    show_hidden: bool = False


def _attrs(node: dict[str, Any]) -> dict[str, list[str]]:
    """``a`` elements -> {name: [values]}; values withheld by the server are marked."""
    result: dict[str, list[str]] = {}
    for a in as_list(node.get("a")):
        if isinstance(a, dict) and a.get("n"):
            value = SUPPRESSED if as_bool(a.get("pd")) else a.get("_content")
            result.setdefault(str(a["n"]), []).append("" if value is None else str(value))
    return mask_secrets(result)


def _node(resp: dict[str, Any], key: str) -> dict[str, Any]:
    return next((x for x in as_list(resp.get(key)) if isinstance(x, dict)), {})


# --------------------------------------------------------------------------- fetchers
def fetch_account(
    client: SoapClient,
    name: str,
    source: str,
    options: Options,
    cos_names: dict[str, str] | None = None,
) -> Entity:
    resp = client.call(
        "GetAccountRequest",
        NS_ADMIN,
        {"applyCos": 1 if options.effective else 0, "account": {"by": "name", "_content": name}},
    )
    node = _node(resp, "account")
    real_name = str(node.get("name") or name)
    attrs = _attrs(node)
    if cos_names and COS_ATTR in attrs:  # IDs differ between servers: compare names
        attrs[COS_ATTR] = [cos_names.get(v, v) for v in attrs[COS_ATTR]]
    aliases = {a: [] for a in attrs.get("zimbraMailAlias", []) if a.lower() != real_name.lower()}
    memberships = {
        m.name: ([] if m.direct else [f"via {m.via}"]) for m in account_membership(client, name)
    }
    return Entity(
        "account",
        real_name,
        source,
        {SECTION_ATTRS: attrs, "aliases": aliases, "memberships": memberships},
    )


def fetch_cos(client: SoapClient, name: str, source: str, options: Options) -> Entity:
    resp = client.call("GetCosRequest", NS_ADMIN, {"cos": {"by": "name", "_content": name}})
    node = _node(resp, "cos")
    return Entity("cos", str(node.get("name") or name), source, {SECTION_ATTRS: _attrs(node)})


def fetch_dl(client: SoapClient, name: str, source: str, options: Options) -> Entity:
    members: list[str] = []
    node: dict[str, Any] = {}
    offset = 0
    while True:
        resp = client.call(
            "GetDistributionListRequest",
            NS_ADMIN,
            {"dl": {"by": "name", "_content": name}, "limit": PAGE_SIZE, "offset": offset},
        )
        page_node = _node(resp, "dl")
        node = node or page_node
        page = [str(scalar(m)) for m in as_list(page_node.get("dlm")) if scalar(m)]
        members += page
        if not as_bool(resp.get("more")) or not page:
            break
        offset += len(page)
    owners: dict[str, list[str]] = {}
    for group in as_list(node.get("owners")):
        for owner in as_list(group.get("owner") if isinstance(group, dict) else None):
            if isinstance(owner, dict) and owner.get("name"):
                owners[str(owner["name"])] = [str(owner.get("type") or "usr")]
    attrs = _attrs(node)
    if as_bool(node.get("dynamic")):
        attrs.setdefault("dynamic", ["TRUE"])
    return Entity(
        "dl",
        str(node.get("name") or name),
        source,
        {SECTION_ATTRS: attrs, "members": {m: [] for m in members}, "owners": owners},
    )


# --------------------------------------------------------------------------- run
def hidden_keys(kind: str, options: Options) -> dict[str, frozenset[str]]:
    return {} if options.show_hidden else {SECTION_ATTRS: HIDDEN_BY_KIND[kind]}


def run_comparison(
    kind: str,
    targets: list[Target],
    password_for: Callable[[Profile], str],
    options: Options | None = None,
    *,
    client_factory: Callable[[Profile, Callable[[], str]], SoapClient] = SoapClient,
) -> Comparison:
    """Log in once per profile, read every target, compare. Read-only."""
    if kind not in KINDS:
        raise ValueError(f"Unknown object kind: {kind}")
    if len(targets) < 2:
        raise ValueError("At least two objects are needed for a comparison.")
    options = options or Options()
    clients: dict[str, SoapClient] = {}
    cos_names: dict[str, dict[str, str]] = {}
    try:
        entities = []
        for target in targets:
            profile = target.profile
            client = clients.get(profile.id)
            if client is None:
                client = client_factory(profile, lambda p=profile: password_for(p))
                clients[profile.id] = client
                client.login()
            if kind == "account":
                if profile.id not in cos_names:
                    cos_names[profile.id] = {c.id: c.name for c in all_cos(client)}
                entity = fetch_account(
                    client, target.name, profile.name, options, cos_names[profile.id]
                )
            elif kind == "cos":
                entity = fetch_cos(client, target.name, profile.name, options)
            else:
                entity = fetch_dl(client, target.name, profile.name, options)
            entities.append(entity)
    finally:
        for client in clients.values():
            client.close()
    return compare(entities, hidden=hidden_keys(kind, options))
