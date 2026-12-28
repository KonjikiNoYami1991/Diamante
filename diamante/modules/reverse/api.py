"""Reverse searches, starting from a person (read-only).

Four questions about an account X, answered with requests verified on the Carbonio SOAP
API reference 4.36.3 (urn:zimbraAdmin) and the directory attribute reference:

* **What X can open** (``access``): rights granted to X or to its groups
  (``GetGrantsRequest`` with ``grantee type="usr" by="name" all="1"``: "include grants
  granted to groups the specified grantee belongs to"), and folders shared with X. No
  request lists the shares *received* by an account without signing in as it, so the
  mailboxes are walked one by one (``GetShareInfoRequest`` with ``owner``) and the shares
  whose grantee is X, one of its aliases, one of its groups, its domain, every
  authenticated user (``all``) or the public (``pub``) are kept. By default only the
  mailboxes of X's domain are walked; every domain on request. Progress and Stop
  (a stopped walk keeps the shares found so far and says so).
* **For whom X can send** (``send``): the grants above whose right is ``sendAs`` or
  ``sendOnBehalfOf`` (open point 22 of the roadmap).
* **Who forwards mail to X** (``forward``): ``SearchDirectoryRequest`` (types accounts
  and resources) on ``zimbraPrefMailForwardingAddress`` (the forwarding the user sees,
  single value, may hold several addresses separated by commas: open point 18) and
  ``zimbraMailForwardingAddress`` (hidden forwarding set by an administrator), for X's
  address and each alias. Distribution lists are not searched here: their members are
  stored in the same attribute and show up in "where X appears".
* **Where X appears** (``appear``): lists X belongs to, directly or through another list
  (``GetAccountMembershipRequest``, ``dl@via``), X's aliases (``zimbraMailAlias``), lists
  X owns (``GetAllDistributionListsRequest`` owners) and calendar resources whose contact
  is X (``zimbraCalResContactEmail``, "email of contact in charge of resource").

User text never goes into an LDAP filter unescaped. Not yet verified on a real server.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from diamante.core.auth import NS_ADMIN
from diamante.core.errors import DiamanteError
from diamante.core.i18n import tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_list, attrs_dict
from diamante.modules.accounts.api import (
    SEND_RIGHTS,
    account_membership,
    get_account,
    validate_email,
)
from diamante.modules.audit_reports.api import (
    PAGE_SIZE,
    Grant,
    distribution_lists,
    grants_for_grantee,
    search_accounts,
    shares_of,
)
from diamante.modules.audit_reports.model import Cancelled, RunControl
from diamante.modules.finder.api import ldap_escape

SEARCHES = ("access", "send", "forward", "appear")
VISIBLE_FORWARD = "zimbraPrefMailForwardingAddress"
HIDDEN_FORWARD = "zimbraMailForwardingAddress"
CONTACT = "zimbraCalResContactEmail"
MAX_MAILBOXES = 20000  # walking shares stops here and says so
EVERYONE = ("all", "pub")


@dataclass(frozen=True)
class Link:
    """One answer: X is linked to ``obj`` in some way."""

    search: str  # access | send | forward | appear
    kind: str  # grant | share | send | forward | forward-hidden | member | alias | owner | contact
    obj: str  # the other object: target, mailbox owner, forwarding account, list...
    detail: str = ""  # right name, share rights, attribute value...
    via: str = ""  # group (or grantee) through which X gets it
    where: str = ""  # folder path of a share
    deny: bool = False
    obj_type: str = ""  # account | dl | resource | domain | "" (what a card can open)


# target types of GetGrants (and SearchDirectory elements) -> object kinds of the GUI
OBJ_TYPES = {
    "account": "account",
    "dl": "dl",
    "group": "dl",
    "calresource": "resource",
    "domain": "domain",
}


@dataclass
class Person:
    """What is needed to recognise X: addresses, groups and domain."""

    name: str
    aliases: list[str] = field(default_factory=list)
    groups: dict[str, str] = field(default_factory=dict)  # list -> via ("" when direct)

    @property
    def domain(self) -> str:
        return self.name.rsplit("@", 1)[1].lower()

    @property
    def addresses(self) -> list[str]:
        return [self.name, *self.aliases]

    def is_me(self, address: str) -> bool:
        return address.lower() in {a.lower() for a in self.addresses}


@dataclass
class Result:
    person: Person
    links: list[Link] = field(default_factory=list)
    mailboxes_walked: int = 0
    mailboxes_failed: list[str] = field(default_factory=list)
    truncated: bool = False  # MAX_MAILBOXES reached
    stopped: bool = False  # the walk was stopped: shares are partial
    walked: bool = False  # the mailboxes were walked for received shares
    all_domains: bool = False

    def of(self, search: str) -> list[Link]:
        return [link for link in self.links if link.search == search]


def person(client: SoapClient, name: str) -> Person:
    name = validate_email(name, "account")
    account = get_account(client, name, ("zimbraMailAlias",))
    groups = {m.name: m.via for m in account_membership(client, account.name or name)}
    return Person(
        name=account.name or name,
        aliases=sorted(account.values("zimbraMailAlias")),
        groups=groups,
    )


# --------------------------------------------------------------------------- grants
def _via(grant: Grant, me: Person) -> str:
    who = grant.grantee_name or grant.grantee_type
    return "" if me.is_me(who) else who


def grant_links(client: SoapClient, me: Person) -> list[Link]:
    """Rights held by X or its groups (``access``), the send rights also under ``send``."""
    links = []
    for g in grants_for_grantee(client, me.name):
        target = g.target_name or g.target_type
        common = {
            "obj": target,
            "detail": g.right,
            "via": _via(g, me),
            "deny": g.deny,
            "obj_type": OBJ_TYPES.get(g.target_type, ""),
        }
        links.append(Link(search="access", kind="grant", **common))
        if g.right in SEND_RIGHTS and g.target_type in ("account", ""):
            links.append(Link(search="send", kind="send", **common))
    return links


# --------------------------------------------------------------------------- shares
def _share_matches(grantee_type: str, grantee_name: str, me: Person) -> str | None:
    """None when the share is not for X, else the "via" text ("" when X directly)."""
    kind, name = grantee_type.lower(), grantee_name.lower()
    if kind == "usr" and me.is_me(name):
        return ""
    if kind == "grp":
        for group in me.groups:
            if group.lower() == name:
                return group
    if kind == "dom" and name == me.domain:
        return name
    if kind in EVERYONE:
        return kind
    return None


def share_links(
    client: SoapClient,
    me: Person,
    *,
    all_domains: bool = False,
    control: RunControl | None = None,
    result: Result | None = None,
) -> list[Link]:
    """Folders shared with X: every mailbox of X's domain (or of every domain) is asked
    for its shares (``GetShareInfoRequest``, one request per mailbox)."""
    control = control or RunControl()
    owners = [
        a.name
        for a in search_accounts(
            client, domain=None if all_domains else me.domain, attrs=("zimbraMailDeliveryAddress",)
        )
        if a.name and not me.is_me(a.name)
    ]
    if result is not None and len(owners) > MAX_MAILBOXES:
        result.truncated = True
    owners = owners[:MAX_MAILBOXES]
    links: list[Link] = []
    for done, owner in enumerate(owners):
        try:
            control.step(done, len(owners), owner)
        except Cancelled:
            if result is not None:
                result.stopped = True
            return links
        if result is not None:
            result.mailboxes_walked = done + 1
        try:
            shares = shares_of(client, owner)
        except DiamanteError:
            if result is not None:
                result.mailboxes_failed.append(owner)
            continue
        for share in shares:
            via = _share_matches(share.grantee_type, share.grantee_name, me)
            if via is None:
                continue
            links.append(
                Link(
                    search="access",
                    kind="share",
                    obj=share.owner or owner,
                    detail=share.rights,
                    via=via,
                    where=share.folder_path,
                    obj_type="account",
                )
            )
    if control.progress is not None:
        control.progress(len(owners), len(owners), "")
    return links


# --------------------------------------------------------------------------- forwarding
def _search(client: SoapClient, query: str, types: str, attrs: tuple[str, ...]) -> list[Any]:
    """Every entry of ``types`` matching ``query`` (paged); items are (element, dict)."""
    out: list[Any] = []
    offset = 0
    while True:
        resp = client.call(
            "SearchDirectoryRequest",
            NS_ADMIN,
            {
                "query": query,
                "types": types,
                "attrs": ",".join(attrs),
                "limit": PAGE_SIZE,
                "offset": offset,
                "applyCos": 0,
            },
        )
        items = [
            (element, item)
            for element in ("account", "calresource")
            for item in as_list(resp.get(element))
            if isinstance(item, dict)
        ]
        out += items
        if not as_bool(resp.get("more")) or not items:
            return out
        offset += len(items)


def _split(values: list[str]) -> list[str]:
    return [p.strip() for v in values for p in v.split(",") if p.strip()]


def forward_links(client: SoapClient, me: Person) -> list[Link]:
    """Accounts and resources forwarding mail to X (visible or hidden forwarding)."""
    parts = []
    for address in me.addresses:
        esc = ldap_escape(address)
        parts += [f"({VISIBLE_FORWARD}=*{esc}*)", f"({HIDDEN_FORWARD}={esc})"]
    query = f"(|{''.join(parts)})"
    links = []
    seen = set()
    for element, item in _search(
        client, query, "accounts,resources", (VISIBLE_FORWARD, HIDDEN_FORWARD)
    ):
        name = str(item.get("name", ""))
        attrs = attrs_dict(item)
        for attr, kind in ((VISIBLE_FORWARD, "forward"), (HIDDEN_FORWARD, "forward-hidden")):
            for target in _split(attrs.get(attr, [])):
                if me.is_me(target) and (name, kind, target.lower()) not in seen:
                    seen.add((name, kind, target.lower()))
                    links.append(
                        Link(
                            search="forward",
                            kind=kind,
                            obj=name,
                            detail=target,
                            obj_type=OBJ_TYPES.get(element, ""),
                        )
                    )
    return links


# --------------------------------------------------------------------------- appearances
def appear_links(client: SoapClient, me: Person) -> list[Link]:
    links = [
        Link(search="appear", kind="member", obj=dl, via=via, obj_type="dl")
        for dl, via in me.groups.items()
    ]
    links += [Link(search="appear", kind="alias", obj=alias) for alias in me.aliases]
    for dl in distribution_lists(client):
        if any(me.is_me(owner) for owner in dl.owners):
            links.append(Link(search="appear", kind="owner", obj=dl.name, obj_type="dl"))
    parts = "".join(f"({CONTACT}={ldap_escape(a)})" for a in me.addresses)
    for _element, item in _search(client, f"(|{parts})", "resources", (CONTACT,)):
        links.append(
            Link(
                search="appear",
                kind="contact",
                obj=str(item.get("name", "")),
                detail=", ".join(attrs_dict(item).get(CONTACT, [])),
                obj_type="resource",
            )
        )
    return links


# --------------------------------------------------------------------------- all
def reverse(
    client: SoapClient,
    name: str,
    searches: tuple[str, ...] = SEARCHES,
    *,
    all_domains: bool = False,
    control: RunControl | None = None,
    walk_shares: bool = True,
) -> Result:
    """Run the chosen searches about ``name``. The mailboxes are walked for received
    shares only for ``access`` and when ``walk_shares`` (it is the slow part)."""
    unknown = set(searches) - set(SEARCHES)
    if unknown:
        raise ValueError(tr("Unknown search: {unknown}", unknown=", ".join(sorted(unknown))))
    return reverse_person(
        client,
        person(client, name),
        searches,
        all_domains=all_domains,
        control=control,
        walk_shares=walk_shares,
    )


def reverse_person(
    client: SoapClient,
    me: Person,
    searches: tuple[str, ...] = SEARCHES,
    *,
    all_domains: bool = False,
    control: RunControl | None = None,
    walk_shares: bool = True,
) -> Result:
    """As :func:`reverse` for a person already read (the account card has its aliases
    and lists)."""
    result = Result(person=me, all_domains=all_domains)
    if "access" in searches or "send" in searches:
        links = grant_links(client, me)
        result.links += [link for link in links if link.search in searches]
    if "forward" in searches:
        result.links += forward_links(client, me)
    if "appear" in searches:
        result.links += appear_links(client, me)
    if "access" in searches and walk_shares:
        result.walked = True
        result.links += share_links(
            client, me, all_domains=all_domains, control=control, result=result
        )
    return result


def add_shares(
    client: SoapClient,
    result: Result,
    *,
    all_domains: bool = False,
    control: RunControl | None = None,
) -> Result:
    """A copy of ``result`` with the folders shared with the person (mailboxes walked),
    replacing shares found before; ``result`` itself is left unchanged."""
    out = Result(
        person=result.person,
        links=[link for link in result.links if link.kind != "share"],
        all_domains=all_domains,
        walked=True,
    )
    out.links += share_links(
        client, out.person, all_domains=all_domains, control=control, result=out
    )
    return out
