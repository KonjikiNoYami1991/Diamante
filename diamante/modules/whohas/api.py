"""Who has access to an account, a distribution list or a folder (read-only).

Requests verified on the Carbonio SOAP API reference (urn:zimbraAdmin, v4.36.3):

* ``GetGrantsRequest`` with ``target`` (type ``account``, ``dl`` or ``domain``, by name):
  every grant on that entry; ``grant/grantee@type`` (usr, grp, all, dom, pub, gst...),
  ``grant/right`` (a right name or an inline ``op.type.attr`` right) with ``deny``.
* ``GetShareInfoRequest`` with ``owner``: the folders an account shares, with whom and
  with which rights (the rights letters are shown as the server sends them).
* ``GetDistributionListRequest``: owners and members of a list (paged).

Groups found as grantees can be expanded to their members (recursively, with a cycle
guard), so "via staff@example.org" shows how each person gets the access.
"""

from __future__ import annotations

from dataclasses import dataclass

from diamante.core.i18n import tr
from diamante.core.soap import SoapClient
from diamante.modules.accounts.api import get_distribution_list, validate_email
from diamante.modules.audit_reports.api import (
    Grant,
    distribution_lists,
    grants_on_target,
    shares_of,
)

TARGETS = ("account", "dl", "folder")
MAX_ENTRIES = 5000
MAX_DEPTH = 5


@dataclass(frozen=True)
class AccessEntry:
    who: str
    who_type: str  # usr | grp | all | dom | pub | gst | ... (GetGrants grantee types)
    kind: str  # grant | domain-grant | share | owner | member
    what: str  # what the access is on: the object, a folder path, a domain
    permission: str  # right name or share rights; "" for members
    via: str = ""  # group chain through which a person gets it
    deny: bool = False


def _grantee(grant: Grant) -> str:
    return grant.grantee_name or grant.grantee_type


def _from_grants(grants: list[Grant], kind: str) -> list[AccessEntry]:
    return [
        AccessEntry(
            who=_grantee(g),
            who_type=g.grantee_type,
            kind=kind,
            what=g.target_name or g.target_type,
            permission=g.right,
            deny=g.deny,
        )
        for g in grants
    ]


def _folder_matches(path: str, folder: str) -> bool:
    path, folder = path.rstrip("/").lower(), folder.rstrip("/").lower()
    return path == folder or path.startswith(folder + "/")


def account_access(client: SoapClient, name: str) -> list[AccessEntry]:
    """Grants on the account, on its domain, and the folders it shares."""
    name = validate_email(name, "account")
    entries = _from_grants(grants_on_target(client, "account", name), "grant")
    domain = name.rsplit("@", 1)[1]
    entries += _from_grants(grants_on_target(client, "domain", domain), "domain-grant")
    entries += folder_access(client, name, None)
    return entries


def folder_access(client: SoapClient, owner: str, folder: str | None) -> list[AccessEntry]:
    """Shares of ``owner`` (only ``folder`` and its subfolders when given)."""
    out = []
    for share in shares_of(client, validate_email(owner, "account")):
        if folder and not _folder_matches(share.folder_path, folder):
            continue
        out.append(
            AccessEntry(
                who=share.grantee_name or share.grantee_type,
                who_type=share.grantee_type,
                kind="share",
                what=share.folder_path,
                permission=share.rights,
            )
        )
    return out


def dl_access(client: SoapClient, name: str, *, include_members: bool = True) -> list[AccessEntry]:
    """Grants on the list (who may send to it, own it...), owners and, optionally, members."""
    from diamante.modules.compare.sources import Options, fetch_dl

    name = validate_email(name, "list")
    entries = _from_grants(grants_on_target(client, "dl", name), "grant")
    entity = fetch_dl(client, name, "", Options())
    for owner, types in entity.sections.get("owners", {}).items():
        entries.append(AccessEntry(owner, types[0] if types else "usr", "owner", name, "owner"))
    if include_members:
        entries += [
            AccessEntry(m, "", "member", name, "") for m in entity.sections.get("members", {})
        ]
    return entries


def expand_groups(
    client: SoapClient, entries: list[AccessEntry], *, max_entries: int = MAX_ENTRIES
) -> list[AccessEntry]:
    """Add one entry per member of every group grantee ("via" the group chain).

    Nested lists are recognised from the list of all distribution lists
    (``GetAllDistributionLists``, read once).
    """
    out = list(entries)
    cache: dict[str, list[str]] = {}
    lists: set[str] = set()
    loaded = False

    def is_list(address: str) -> bool:
        nonlocal loaded
        if not loaded:
            lists.update(d.name.lower() for d in distribution_lists(client))
            loaded = True
        return address.lower() in lists

    def members(group: str) -> list[str]:
        if group not in cache:
            cache[group] = get_distribution_list(client, group).members
        return cache[group]

    def walk(entry: AccessEntry, group: str, chain: tuple[str, ...], depth: int) -> None:
        if depth > MAX_DEPTH:
            return
        for member in members(group):
            if len(out) >= max_entries:
                return
            if member.lower() in {c.lower() for c in chain}:
                continue  # a cycle of nested lists
            out.append(
                AccessEntry(
                    member,
                    "usr",
                    entry.kind,
                    entry.what,
                    entry.permission,
                    " → ".join(chain),
                    entry.deny,
                )
            )
            if is_list(member):
                walk(entry, member, (*chain, member), depth + 1)

    for entry in entries:
        if entry.who_type == "grp" and entry.kind != "member":
            walk(entry, entry.who, (entry.who,), 1)
    return out


def lookup(
    client: SoapClient,
    target: str,
    name: str,
    *,
    folder: str | None = None,
    expand: bool = False,
    include_members: bool = True,
) -> list[AccessEntry]:
    if target == "account":
        entries = account_access(client, name)
    elif target == "dl":
        entries = dl_access(client, name, include_members=include_members)
    elif target == "folder":
        if not folder:
            raise ValueError(tr("Give the folder path (e.g. /Calendar)."))
        entries = folder_access(client, name, folder)
    else:
        raise ValueError(tr("Unknown target: {target}", target=target))
    return expand_groups(client, entries) if expand else entries
