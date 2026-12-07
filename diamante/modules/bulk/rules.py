"""Which attributes bulk operations may write (a deny-list, as agreed for M15).

Any attribute may be written except:

* system and identity attributes of the object itself (``NEVER_WRITTEN``): its ID, its
  addresses, where its mailbox lives, bookkeeping kept by the server (names ending in
  ``Timestamp`` too) and attributes changed only through their own requests (aliases,
  password);
* secrets (:func:`diamante.modules.compare.diff.is_secret_attr`): never read in clear,
  never copied;
* when *copying* from another object (alignment, clone), also the personal identity
  attributes (``NOT_COPIED``: names, display name, sender identities), which belong to
  one person. A CSV may still set them, row by row.
"""

from __future__ import annotations

from diamante.modules.compare.diff import is_secret_attr
from diamante.modules.compare.sources import IDENTITY_ATTRS

NEVER_WRITTEN = frozenset(
    {
        "objectclass",
        "zimbraid",
        "uid",
        "mail",
        "cn",
        "zimbramailhost",
        "zimbramailtransport",
        "zimbramaildeliveryaddress",
        "zimbramailcanonicaladdress",
        "zimbramailalias",  # aliases: AddAccountAlias / RemoveAccountAlias
        "zimbrapasswordmodifiedtime",
        "zimbraauthtokenvalidityvalue",
        "zimbraisadminaccount",
        "zimbraisdelegatedadminaccount",
        "zimbraisdomainadminaccount",
        "zimbraissystemresource",
        "zimbraissystemaccount",
        "zimbracreatetimestamp",
        "zimbralastlogontimestamp",
        "zimbramailboxlocation",
        "zimbramailstoreid",
        "zimbracalrestype",
    }
)
NOT_COPIED = frozenset(n.lower() for n in IDENTITY_ATTRS)


def deny_reason(name: str, *, kind: str = "account", copying: bool = False) -> str | None:
    """Why ``name`` cannot be written, or None if it can."""
    low = name.strip().lower()
    if not low:
        return "empty attribute name"
    if is_secret_attr(name):
        return "secret"
    if low in NEVER_WRITTEN or low.endswith("timestamp"):
        return "system attribute"
    if kind == "dl" and low == "zimbramailforwardingaddress":
        return "list members are changed as members"
    if copying and low in NOT_COPIED:
        return "personal identity attribute"
    return None


def is_writable(name: str, *, kind: str = "account", copying: bool = False) -> bool:
    return deny_reason(name, kind=kind, copying=copying) is None


def check_writable(name: str, *, kind: str = "account", copying: bool = False) -> None:
    reason = deny_reason(name, kind=kind, copying=copying)
    if reason is not None:
        raise ValueError(f"Attribute {name} is not written by bulk operations ({reason}).")
