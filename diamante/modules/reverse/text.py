"""Reverse-search answers in words, for the page and the CLI text output (no Qt here)."""

from __future__ import annotations

from diamante.core.i18n import t
from diamante.modules.accounts.shares import rights_text
from diamante.modules.reverse.api import Link


def detail_text(link: Link) -> str:
    """Share letters as a level, known right names in words; a denied right says so."""
    if link.kind == "share" and link.detail:
        shown = rights_text(link.detail)
    elif link.kind in ("grant", "send") and link.detail:
        label = t(f"account.rights.{link.detail}")
        shown = link.detail if label.startswith("account.rights.") else label
    else:
        shown = link.detail
    return t("who.denied", right=shown) if link.deny else shown
