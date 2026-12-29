"""A comparison in words: the label of an attribute instead of its name and the meaning
of a value instead of its code, as the cards of the objects show them (no Qt here).

Labels come from the forms of the cards (``account.attr.*``, ``dl.prop.*``,
``res.prop.*``, ``dom.set.*``, ``dom.pol.*``) and then from the attribute catalogues
(``features.json`` for accounts, resources and classes of service, ``domain.json`` for
domains). An attribute without a label keeps its own name. Raw names and values stay in
``--json``, in snapshots and behind the "technical names" switch.
"""

from __future__ import annotations

from functools import cache

from diamante.core.attrcat import Attr
from diamante.core.i18n import t
from diamante.modules.compare.diff import OWN_WORDS, SECTION_ATTRS, Row, display_key, shown_values

# Where the label of an attribute is looked for first, by kind of object.
_PREFIXES: dict[str, tuple[str, ...]] = {
    "account": ("account.attr.",),
    "resource": ("res.prop.", "account.attr."),
    "dl": ("dl.prop.", "account.attr."),
    "cos": ("dom.pol.",),
    "domain": ("dom.set.",),
}
_DEPRECATED = "dom.dep."
GROUP_SEP = " \u203a "  # group, then label


@cache
def _catalogue(kind: str) -> dict[str, Attr]:
    from diamante.modules.accounts import features
    from diamante.modules.domains import api as domains_api

    if kind == "domain":
        attrs = domains_api.domain_catalog()
    elif kind == "cos":
        attrs = features.catalog(features.COS)
    elif kind in ("account", "resource", "dl"):
        attrs = features.catalog()
    else:
        attrs = ()
    return {a.name: a for a in attrs}


def labelled(kind: str, attr: str) -> bool:
    return label(kind, attr) != attr


def label(kind: str, attr: str) -> str:
    """The name of an attribute in words, or the attribute name when it has none."""
    for prefix in _PREFIXES.get(kind, ()):
        shown = t(f"{prefix}{attr}")
        if shown != f"{prefix}{attr}":
            return shown
    shown = t(f"{_DEPRECATED}{attr}")  # quota attributes replaced by the unified quota
    if shown != f"{_DEPRECATED}{attr}":
        return shown
    entry = _catalogue(kind).get(attr)
    if entry is None or not entry.labelled:
        return attr
    # a catalogue label is written to be read under its group ("Minimum length")
    return f"{entry.group_label}{GROUP_SEP}{entry.label}"


def value(kind: str, attr: str, raw: str) -> str:
    """One value in words: Yes/No, a state, a duration, a size, the meaning of a code."""
    from diamante.modules.accounts import text as account_text
    from diamante.modules.domains import text as domain_text

    if raw in OWN_WORDS:
        return raw  # translated by ``shown_values``
    if kind in ("cos", "domain") or attr in domain_text.BYTES:
        shown = domain_text.value_text(attr, raw)
    else:
        shown = account_text.value_text(attr, raw)
    if shown != raw:
        return shown
    entry = _catalogue(kind).get(attr)
    if entry is not None:
        if entry.type == "duration":
            return domain_text.duration(attr, raw)
        shown = entry.words(raw)
        if shown != raw:
            return shown
    return account_text.boolean(raw)


def key_text(kind: str, section: str, key: str, *, technical: bool = False) -> str:
    """The first cell of a row: an attribute in words, any other key as it is shown."""
    if section != SECTION_ATTRS or technical:
        return display_key(key)
    return label(kind, key)


def cells(
    kind: str, section: str, row: Row, present: str = "✓", *, technical: bool = False
) -> list[str]:
    """One printable cell per object, values in words (secrets stay "••• 1")."""
    if section != SECTION_ATTRS or technical or row.secret:
        return shown_values(row, present)
    out = []
    for values in row.values:
        if values is None:
            out.append("")
        elif not values:
            out.append(present)
        else:
            out.append("\n".join(t_own(value(kind, row.key, v)) for v in values))
    return out


def t_own(text: str) -> str:
    from diamante.core.i18n import tr

    return tr(text) if text in OWN_WORDS else text


def sort_key(kind: str, section: str, row: Row) -> tuple[int, str]:
    """The attributes of the card first, then the catalogue ones group by group, then
    those without a label, by name."""
    shown = key_text(kind, section, row.key)
    if section != SECTION_ATTRS:
        return (0, shown.lower())
    rank = 2 if shown == row.key else (1 if GROUP_SEP in shown else 0)
    return (rank, shown.lower())
