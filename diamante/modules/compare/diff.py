"""Side-by-side comparison of directory objects, independent of the server and the UI.

An :class:`Entity` is a snapshot of one object (an account, a COS, a list) as a set of
named sections; each section maps a key (an attribute name, an alias, a list name...)
to its values. :func:`compare` lines the sections of two or more entities up key by key.
Values of secret attributes never reach an entity: :func:`mask_secrets` replaces them
with a keyed digest, so they can be compared ("same" / "different") but not shown.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from collections.abc import Iterable
from dataclasses import dataclass, field

from diamante.core import secrets
from diamante.core.errors import ConfigError
from diamante.core.i18n import tr

SAME = "same"
DIFFERENT = "different"
MISSING = "missing"  # present in some objects only, equal where present
STATUSES = (SAME, DIFFERENT, MISSING)

SECTION_ATTRS = "attrs"
SECRET_PREFIX = "\x00secret:"  # noqa: S105 - a marker, not a password

# Attributes that hold secrets or secret material (never shown, compared by digest).
_SECRET_EXACT = frozenset(
    {"userpassword", "zimbraauthtokens", "zimbrapasswordhistory", "zimbraprefpop3password"}
)
_SECRET_PARTS = ("secret", "privatekey", "tokenkey", "scratchcode", "appspecificpassword")

DIGEST_KEY_NAME = "secret-digest"
_digest_key: bytes | None = None


def digest_key() -> bytes:
    """Key of the secret digests: kept in the OS keyring so that digests saved in
    snapshots stay comparable between runs; a per-process key if no keyring works.
    Call it once on the main thread (keyring backends may not be thread-safe)."""
    global _digest_key
    if _digest_key is None:
        try:
            _digest_key = secrets.local_key(DIGEST_KEY_NAME)
        except ConfigError:
            _digest_key = os.urandom(32)
    return _digest_key


def is_secret_attr(name: str) -> bool:
    low = name.lower()
    return low in _SECRET_EXACT or any(part in low for part in _SECRET_PARTS)


def mask_secrets(attrs: dict[str, list[str]]) -> dict[str, list[str]]:
    """A copy of ``attrs`` with the values of secret attributes replaced by digests."""
    out: dict[str, list[str]] = {}
    for name, values in attrs.items():
        if is_secret_attr(name):
            out[name] = [
                SECRET_PREFIX + hmac.new(digest_key(), v.encode(), hashlib.sha256).hexdigest()
                for v in values
            ]
        else:
            out[name] = list(values)
    return out


@dataclass(frozen=True)
class Entity:
    kind: str  # account | cos | dl
    name: str
    source: str  # profile name the object was read from
    sections: dict[str, dict[str, list[str]]] = field(default_factory=dict)

    def label(self, *, with_source: bool) -> str:
        return f"{self.name} ({self.source})" if with_source else self.name


@dataclass(frozen=True)
class Row:
    key: str
    # One entry per entity: the sorted values, or None when the key is absent there.
    values: tuple[tuple[str, ...] | None, ...]
    status: str
    secret: bool = False

    @property
    def differs(self) -> bool:
        return self.status != SAME


@dataclass
class Section:
    id: str
    rows: list[Row] = field(default_factory=list)
    hidden: int = 0  # rows left out because their key is hidden by default

    def counts(self) -> dict[str, int]:
        result = dict.fromkeys(STATUSES, 0)
        for row in self.rows:
            result[row.status] += 1
        return result


@dataclass
class Comparison:
    kind: str
    entities: list[Entity]
    sections: list[Section]

    @property
    def cross_source(self) -> bool:
        return len({e.source for e in self.entities}) > 1

    def labels(self) -> list[str]:
        return [e.label(with_source=self.cross_source) for e in self.entities]

    @property
    def differences(self) -> int:
        return sum(1 for s in self.sections for r in s.rows if r.differs)


def row_status(values: tuple[tuple[str, ...] | None, ...]) -> str:
    present = [v for v in values if v is not None]
    if len(set(present)) > 1:
        return DIFFERENT
    return MISSING if len(present) < len(values) else SAME


def compare_maps(
    maps: list[dict[str, list[str]]],
    *,
    hidden: Iterable[str] = (),
    secret: bool | None = None,
) -> tuple[list[Row], int]:
    """Line ``maps`` up key by key. Keys in ``hidden`` are counted, not compared."""
    hidden_low = {h.lower() for h in hidden}
    keys = sorted({k for m in maps for k in m}, key=str.lower)
    rows, skipped = [], 0
    for key in keys:
        if key.lower() in hidden_low or (hidden_low and key.lower().endswith("timestamp")):
            skipped += 1
            continue
        values = tuple(tuple(sorted(m[key])) if key in m else None for m in maps)
        rows.append(
            Row(
                key=key,
                values=values,
                status=row_status(values),
                secret=is_secret_attr(key) if secret is None else secret,
            )
        )
    return rows, skipped


def compare(
    entities: list[Entity],
    *,
    hidden: dict[str, Iterable[str]] | None = None,
) -> Comparison:
    """Compare two or more entities of the same kind, section by section.

    ``hidden`` maps a section id to the keys left out of it (identity and volatile
    attributes); attribute names ending in ``Timestamp`` are left out with them.
    """
    if len(entities) < 2:
        raise ValueError(tr("At least two objects are needed for a comparison."))
    kinds = {e.kind for e in entities}
    if len(kinds) != 1:
        raise ValueError(tr("Objects of different kinds cannot be compared."))
    hidden = hidden or {}
    section_ids: list[str] = []
    for entity in entities:
        section_ids += [s for s in entity.sections if s not in section_ids]
    sections = []
    for sid in section_ids:
        rows, skipped = compare_maps(
            [e.sections.get(sid, {}) for e in entities],
            hidden=hidden.get(sid, ()),
            secret=None if sid == SECTION_ATTRS else False,
        )
        sections.append(Section(sid, rows, skipped))
    return Comparison(kinds.pop(), entities, sections)


# Words Diamante itself puts among the values read (kept in English in snapshots and JSON,
# so that they compare the same in every language).
OWN_WORDS = ("(permission denied)", "public", "all users", "domain", "guest")


def display_key(key: str) -> str:
    """A row's key as shown: the grantee of a shared folder in the chosen language."""
    head, arrow, grantee = key.rpartition(" → ")
    return f"{head}{arrow}{tr(grantee)}" if arrow and grantee in OWN_WORDS else key


def shown_values(row: Row, present: str = "✓") -> list[str]:
    """``display_values`` for people: Diamante's own words in the chosen language."""
    return [tr(c) if c in OWN_WORDS else c for c in display_values(row, present)]


def display_values(row: Row, present: str = "✓") -> list[str]:
    """One printable cell per entity. Secrets become "••• 1", "••• 2"... by distinct value;
    keys without values (aliases, members) show ``present`` where present."""
    if row.secret:
        order: dict[tuple[str, ...], int] = {}
        cells = []
        for value in row.values:
            if value is None:
                cells.append("")
            else:
                cells.append(f"••• {order.setdefault(value, len(order) + 1)}")
        return cells
    return ["" if v is None else ("\n".join(v) if v else present) for v in row.values]
