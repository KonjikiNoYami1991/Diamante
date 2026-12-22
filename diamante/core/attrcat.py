"""Attribute catalogues: the settings Diamante shows one by one (account features and
preferences, server and global configuration), read from JSON files built by
``tools/attr_catalog.py`` from the official table of directory attributes.

Each catalogue has a locale prefix: ``<prefix>.<name>`` is the label of an attribute,
``<prefix>.group.<group>`` the name of its group and ``<prefix>.v.<value>`` an allowed
value in words. An attribute without a label is shown under its own name."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from diamante.core.i18n import t
from diamante.core.values import parse_gentime


@dataclass(frozen=True)
class Attr:
    name: str
    group: str
    type: str  # boolean, string, enum, integer, long, port, duration, gentime, email…
    prefix: str
    multi: bool = False
    default: tuple[str, ...] = ()
    values: tuple[str, ...] = ()
    min: int | None = None
    max: int | None = None
    scope: tuple[str, ...] = ()  # where it may be set (catalogue specific), empty = anywhere
    restart: tuple[str, ...] = ()  # services to restart after a change

    @property
    def label(self) -> str:
        key = f"{self.prefix}.{self.name}"
        words = t(key)
        return self.name if words == key else words

    @property
    def labelled(self) -> bool:
        return t(f"{self.prefix}.{self.name}") != f"{self.prefix}.{self.name}"

    @property
    def group_label(self) -> str:
        return t(f"{self.prefix}.group.{self.group}")

    def words(self, value: str) -> str:
        """A value in words: Yes/No, the meaning of an allowed value, or the value."""
        if self.type == "boolean" and value.upper() in ("TRUE", "FALSE"):
            return t("report.yes") if value.upper() == "TRUE" else t("report.no")
        if self.type == "enum":
            key = f"{self.prefix}.v.{value}"
            shown = t(key)
            return value if shown == key else shown
        if self.type == "gentime" and (moment := parse_gentime(value)) is not None:
            return f"{moment.astimezone():%Y-%m-%d %H:%M}"
        return value


def _int(value: object) -> int | None:
    try:
        return int(str(value))
    except ValueError:
        return None


@cache
def load(path: Path, prefix: str) -> tuple[Attr, ...]:
    entries = json.loads(path.read_text(encoding="utf-8"))
    return tuple(
        Attr(
            name=e["name"],
            group=e["group"],
            type=e["type"],
            prefix=prefix,
            multi=bool(e.get("multi")),
            default=tuple(e.get("default", [])),
            values=tuple(e.get("values", [])),
            min=_int(e["min"]) if "min" in e else None,
            max=_int(e["max"]) if "max" in e else None,
            scope=tuple(e.get("scope", [])),
            restart=tuple(e.get("restart", [])),
        )
        for e in entries
    )


@dataclass
class Values:
    """What an object has: ``effective`` (with inherited values) and ``own`` (set on
    the object itself)."""

    effective: dict[str, list[str]] = field(default_factory=dict)
    own: dict[str, list[str]] = field(default_factory=dict)
