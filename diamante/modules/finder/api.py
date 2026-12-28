"""Search everywhere, address owners, alias conflicts and nested lists (read-only).

Requests verified on the Carbonio SOAP API reference (urn:zimbraAdmin, v4.36.3):

* ``SearchDirectoryRequest`` with ``query`` (an LDAP filter, RFC 2254), ``types``
  (``accounts,distributionlists,aliases,resources``), ``attrs``, ``limit``/``offset``;
  the response holds ``account``, ``dl``, ``alias`` (``targetName``, ``type``) and
  ``calresource`` elements, plus ``more``. ``domains`` is also a legal type (search as
  you type, :func:`quick_search`), but "a domain admin can't specify domains as a type".
* ``GetAllDistributionListsRequest`` (which addresses are lists) and
  ``GetDistributionListRequest`` (members, paged) for the tree of nested lists.

User text is never pasted into a filter as is: RFC 2254 special characters are escaped.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from diamante.core.auth import NS_ADMIN
from diamante.core.errors import PermissionDenied
from diamante.core.i18n import tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_list, attrs_dict, first
from diamante.modules.accounts.api import get_distribution_list, validate_email
from diamante.modules.audit_reports.api import PAGE_SIZE, distribution_lists

KINDS = ("account", "dl", "alias", "resource")
QUICK_KINDS = (*KINDS, "domain")
_ELEMENTS = {
    "account": "account",
    "dl": "dl",
    "alias": "alias",
    "calresource": "resource",
    "domain": "domain",
}
_TYPES = {
    "account": "accounts",
    "dl": "distributionlists",
    "alias": "aliases",
    "resource": "resources",
    "domain": "domains",
}
SEARCH_ATTRS = (
    "displayName",
    "mail",
    "zimbraMailAlias",
    "zimbraAccountStatus",
    "zimbraMailStatus",
)
# The attributes a free text is matched against (the same set the admin console uses).
TEXT_ATTRS = ("mail", "zimbraMailAlias", "zimbraMailDeliveryAddress", "cn", "displayName", "uid")
DOMAIN_ATTRS = ("zimbraDomainName",)
MAX_RESULTS = 1000
QUICK_LIMIT = 25
QUICK_MIN_CHARS = 3
MAX_DEPTH = 10
MAX_NODES = 5000


def ldap_escape(value: str) -> str:
    """Escape a value for an LDAP filter (RFC 2254: ``* ( ) \\`` and NUL)."""
    out = []
    for ch in value:
        if ch in "*()\\\0":
            out.append(f"\\{ord(ch):02x}")
        else:
            out.append(ch)
    return "".join(out)


def text_filter(text: str, attrs: tuple[str, ...] = TEXT_ATTRS) -> str:
    """``(|(mail=*text*)(cn=*text*)...)`` with ``text`` escaped; ``*`` in the text is a
    literal character, never a wildcard."""
    text = text.strip()
    if not text:
        raise ValueError(tr("Give something to search for."))
    needle = ldap_escape(text)
    return "(|" + "".join(f"({a}=*{needle}*)" for a in attrs) + ")"


@dataclass(frozen=True)
class DirEntry:
    kind: str  # account | dl | alias | resource
    name: str
    id: str
    display: str = ""
    status: str = ""
    target: str = ""  # aliases: the object the alias points to
    target_type: str = ""
    addresses: tuple[str, ...] = ()  # primary address and aliases (mail, zimbraMailAlias)
    dynamic: bool = False


def _entry(element: str, item: dict[str, Any]) -> DirEntry:
    kind = _ELEMENTS[element]
    attrs = attrs_dict(item)
    name = str(item.get("name", ""))
    addresses = {name.lower()} if name else set()
    for attr in ("mail", "zimbraMailAlias"):
        addresses.update(v.lower() for v in attrs.get(attr, []) if v)
    return DirEntry(
        kind=kind,
        name=name,
        id=str(item.get("id", "")),
        display=first(attrs, "displayName") or "",
        status=first(attrs, "zimbraAccountStatus") or first(attrs, "zimbraMailStatus") or "",
        target=str(item.get("targetName", "")) if kind == "alias" else "",
        target_type=str(item.get("type", "")) if kind == "alias" else "",
        addresses=tuple(sorted(addresses)),
        dynamic=as_bool(item.get("dynamic")) if kind == "dl" else False,
    )


def search_directory(
    client: SoapClient,
    query: str,
    *,
    kinds: tuple[str, ...] = KINDS,
    domain: str | None = None,
    max_results: int = MAX_RESULTS,
    one_page: bool = False,
) -> Iterator[DirEntry]:
    """Every object of ``kinds`` matching the LDAP filter ``query`` (paged, capped;
    ``one_page``: only the first page, for search as you type)."""
    unknown = set(kinds) - set(QUICK_KINDS)
    if unknown or not kinds:
        raise ValueError(
            tr("Unknown kinds: {unknown}", unknown=", ".join(sorted(unknown)) or "(none)")
        )
    offset, returned = 0, 0
    while True:
        req: dict[str, Any] = {
            "types": ",".join(_TYPES[k] for k in kinds),
            "attrs": ",".join(SEARCH_ATTRS),
            "limit": min(PAGE_SIZE, max_results),
            "offset": offset,
            "applyCos": 0,
            "applyConfig": 0,
        }
        if query:
            req["query"] = query
        if domain:
            req["domain"] = domain
        resp = client.call("SearchDirectoryRequest", NS_ADMIN, req)
        page = 0
        for element in _ELEMENTS:
            for item in as_list(resp.get(element)):
                if isinstance(item, dict):
                    page += 1
                    yield _entry(element, item)
                    returned += 1
                    if returned >= max_results:
                        return
        if one_page or not as_bool(resp.get("more")) or not page:
            return
        offset += page


def search(
    client: SoapClient,
    text: str,
    *,
    kinds: tuple[str, ...] = KINDS,
    domain: str | None = None,
    max_results: int = MAX_RESULTS,
) -> list[DirEntry]:
    """Free-text search over accounts, lists, aliases and resources."""
    found = search_directory(
        client, text_filter(text), kinds=kinds, domain=domain, max_results=max_results
    )
    return sorted(found, key=lambda e: (KINDS.index(e.kind), e.name.lower()))


def quick_search(
    client: SoapClient,
    text: str,
    *,
    limit: int = QUICK_LIMIT,
    domains: bool = True,
) -> tuple[list[DirEntry], bool]:
    """Search as you type: one ``SearchDirectoryRequest`` (no paging) over accounts,
    lists, aliases, resources and, if ``domains``, domains. Best matches first (exact
    name, then names starting with the text). Returns ``(entries, domains_allowed)``:
    a domain admin may not search domains, so on a permission fault the search is
    repeated without them and the caller can stop asking."""
    text = text.strip()
    if len(text) < QUICK_MIN_CHARS:
        return [], domains
    kinds = QUICK_KINDS if domains else KINDS
    attrs = (*TEXT_ATTRS, *DOMAIN_ATTRS) if domains else TEXT_ATTRS
    try:
        found = list(
            search_directory(
                client, text_filter(text, attrs), kinds=kinds, max_results=limit, one_page=True
            )
        )
    except PermissionDenied:
        if not domains:
            raise
        return quick_search(client, text, limit=limit, domains=False)[0], False
    needle = text.lower()

    def rank(e: DirEntry) -> tuple[int, int, str]:
        name = e.name.lower()
        closeness = 0 if name == needle else 1 if name.startswith(needle) else 2
        return closeness, QUICK_KINDS.index(e.kind), name

    return sorted(found, key=rank), domains


@dataclass(frozen=True)
class Owners:
    """Who an address belongs to. More than one owner is a conflict."""

    address: str
    owners: list[DirEntry]  # accounts, lists, resources using the address
    aliases: list[DirEntry]  # alias entries named like the address

    @property
    def conflict(self) -> bool:
        claimed = {o.name.lower() for o in self.owners}
        claimed |= {a.target.lower() for a in self.aliases if a.target}
        return len(claimed) > 1

    @property
    def dangling(self) -> list[DirEntry]:
        """Alias entries that point nowhere (no target, or a target not using it)."""
        names = {o.name.lower() for o in self.owners}
        return [a for a in self.aliases if not a.target or a.target.lower() not in names]


def owner_of(client: SoapClient, address: str) -> Owners:
    """Whose is this address? Accounts/lists/resources that use it, and alias entries."""
    address = validate_email(address, "address").lower()
    local = address.split("@", 1)[0]
    escaped = ldap_escape(address)
    query = (
        f"(|(mail={escaped})(zimbraMailAlias={escaped})"
        f"(zimbraMailDeliveryAddress={escaped})(uid={ldap_escape(local)}))"
    )
    owners, aliases = [], []
    for entry in search_directory(client, query):
        if entry.kind == "alias":
            if entry.name.lower() == address:
                aliases.append(entry)
        elif address in entry.addresses:
            owners.append(entry)
    return Owners(address, owners, aliases)


@dataclass(frozen=True)
class Conflict:
    address: str
    kind: str  # shared | dangling
    objects: tuple[str, ...]


def conflicts(
    client: SoapClient, *, domain: str | None = None, max_results: int = 100_000
) -> list[Conflict]:
    """Addresses used by more than one object, and aliases pointing nowhere.

    With ``domain`` only that domain is read, so an alias whose target lives in another
    domain is not reported as dangling.
    """
    by_address: dict[str, set[str]] = {}
    aliases: list[DirEntry] = []
    names: set[str] = set()
    for entry in search_directory(client, "", domain=domain, max_results=max_results):
        if entry.kind == "alias":
            aliases.append(entry)
            continue
        names.add(entry.name.lower())
        for address in entry.addresses:
            by_address.setdefault(address, set()).add(entry.name)
    out = [
        Conflict(address, "shared", tuple(sorted(objs)))
        for address, objs in by_address.items()
        if len(objs) > 1
    ]
    for alias in aliases:
        target = alias.target.lower()
        if not target or (domain is None and target not in names):
            out.append(Conflict(alias.name.lower(), "dangling", (alias.target,)))
    return sorted(out, key=lambda c: (c.kind, c.address))


# --------------------------------------------------------------------------- nested lists
@dataclass
class Node:
    name: str
    kind: str  # list | member | cycle | deep
    children: list[Node] = field(default_factory=list)

    def walk(self) -> Iterator[tuple[int, Node]]:
        stack: list[tuple[int, Node]] = [(0, self)]
        while stack:
            depth, node = stack.pop()
            yield depth, node
            stack.extend((depth + 1, c) for c in reversed(node.children))


@dataclass(frozen=True)
class ListTree:
    root: Node
    recipients: list[str]  # unique addresses that are not lists (who actually gets mail)
    cycles: list[str]  # "a → b → a"
    lists: int  # lists walked (root included)
    truncated: bool  # MAX_DEPTH or MAX_NODES reached


def dl_tree(
    client: SoapClient,
    name: str,
    *,
    max_depth: int = MAX_DEPTH,
    max_nodes: int = MAX_NODES,
    progress: Callable[[str], None] | None = None,
) -> ListTree:
    """The tree of a list's members, nested lists opened, with cycles reported."""
    name = validate_email(name, "list")
    all_lists = {d.name.lower() for d in distribution_lists(client)}
    all_lists.add(name.lower())
    cache: dict[str, list[str]] = {}
    recipients: dict[str, str] = {}
    cycles: list[str] = []
    walked: set[str] = set()
    count = 0
    truncated = False

    def members(group: str) -> list[str]:
        key = group.lower()
        if key not in cache:
            if progress:
                progress(group)
            cache[key] = get_distribution_list(client, group).members
            walked.add(key)
        return cache[key]

    def build(node: Node, chain: tuple[str, ...]) -> None:
        nonlocal count, truncated
        for member in members(node.name):
            if count >= max_nodes:
                truncated = True
                return
            count += 1
            key = member.lower()
            if key in all_lists:
                if key in {c.lower() for c in chain}:
                    cycles.append(" → ".join((*chain, member)))
                    node.children.append(Node(member, "cycle"))
                elif len(chain) >= max_depth:
                    truncated = True
                    node.children.append(Node(member, "deep"))
                else:
                    child = Node(member, "list")
                    node.children.append(child)
                    build(child, (*chain, member))
            else:
                recipients.setdefault(key, member)
                node.children.append(Node(member, "member"))

    root = Node(name, "list")
    build(root, (name,))
    return ListTree(
        root=root,
        recipients=sorted(recipients.values(), key=str.lower),
        cycles=cycles,
        lists=len(walked),
        truncated=truncated,
    )
