"""Groups of the sidebar: every module page belongs to one group (unknown ones to "other").

The order inside a group is the order below; favourite pages move to the "favourites"
group at the top. The Overview (home) page is always first.
"""

from __future__ import annotations

GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("monitoring", ("health", "history", "queue", "doctor")),
    ("users", ("accounts", "onboarding", "logins", "lists", "resources")),
    # everything that looks for something or puts two things side by side, in one place
    ("search", ("finder", "compare", "whohas", "reverse")),
    ("mailboxes", ("mailbox", "calendar", "signatures", "watcher")),
    ("admin", ("domains", "servers", "admins", "bulk", "audit_reports")),
)
FAVOURITES = "favourites"
OTHER = "other"
GROUP_ICONS = {FAVOURITES: "★"}  # other groups: words only (no emoji, consistent fonts)


def group_of(module_id: str) -> str:
    for group, members in GROUPS:
        if module_id in members:
            return group
    return OTHER


def arrange(module_ids: list[str], favourites: list[str]) -> list[tuple[str, list[str]]]:
    """Groups in display order with their pages; empty groups are left out."""
    favs = [m for m in module_ids if m in favourites]
    out: list[tuple[str, list[str]]] = [(FAVOURITES, favs)] if favs else []
    order = {m: i for _g, members in GROUPS for i, m in enumerate(members)}
    for group in [g for g, _m in GROUPS] + [OTHER]:
        pages = [m for m in module_ids if group_of(m) == group and m not in favs]
        pages.sort(key=lambda m: order.get(m, len(order)))
        if pages:
            out.append((group, pages))
    return out
