"""Who-has-access entries in words, for the page and the CLI text output (no Qt here).
``--json`` stays raw."""

from __future__ import annotations

from diamante.core.i18n import t
from diamante.modules.accounts.shares import rights_text
from diamante.modules.whohas.api import AccessEntry

# GetGrants grantee types (GrantRight reference): usr, grp, egp, all, dom, edom, gst,
# key, pub, cos.
GRANTEE_TYPES = ("usr", "grp", "egp", "all", "dom", "edom", "gst", "key", "pub", "cos")


def who_type_text(who_type: str) -> str:
    return t(f"who.gt.{who_type}") if who_type in GRANTEE_TYPES else who_type


def permission_text(entry: AccessEntry) -> str:
    """Folder share letters as a level, known right names in words, others as they are;
    a denied right says so."""
    if not entry.permission:
        return ""
    if entry.kind == "share":
        shown = rights_text(entry.permission)
    else:
        label = t(f"account.rights.{entry.permission}")
        shown = entry.permission if label.startswith("account.rights.") else label
    return t("who.denied", right=shown) if entry.deny else shown
