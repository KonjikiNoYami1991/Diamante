"""Account features and preferences (``zimbraFeature*``, ``zimbraPref*``, ``carbonio*``):
the catalogue in ``features.json`` (built by ``tools/attr_catalog.py`` from the
attribute definitions of the Carbonio mailbox source) with labels and values in words.

An account either sets a value itself or inherits it from its class of service
(GetAccount with ``applyCos`` 1 gives the value in effect, with 0 only the account's
own). Removing the account's value (an empty value in ModifyAccount) goes back to the
class of service."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules.accounts import api

CATALOG = Path(__file__).with_name("features.json")


@dataclass(frozen=True)
class Feature:
    name: str
    group: str
    type: str  # boolean | string | astring | enum | integer | duration | email | cs_emailp
    multi: bool = False
    default: tuple[str, ...] = ()
    values: tuple[str, ...] = ()
    min: int | None = None
    max: int | None = None

    @property
    def label(self) -> str:
        return t(f"feat.{self.name}")


@cache
def catalog() -> tuple[Feature, ...]:
    entries = json.loads(CATALOG.read_text(encoding="utf-8"))
    out = []
    for e in entries:
        out.append(
            Feature(
                name=e["name"],
                group=e["group"],
                type=e["type"],
                multi=bool(e.get("multi")),
                default=tuple(e.get("default", [])),
                values=tuple(e.get("values", [])),
                min=int(e["min"]) if "min" in e else None,
                max=int(e["max"]) if "max" in e else None,
            )
        )
    return tuple(out)


def names() -> frozenset[str]:
    return frozenset(f.name for f in catalog())


def groups() -> list[str]:
    return list(dict.fromkeys(f.group for f in catalog()))


def value_words(feature: Feature, value: str) -> str:
    """A value in words: Yes/No, the meaning of an enum value, or the value itself."""
    if feature.type == "boolean":
        upper = value.upper()
        if upper in ("TRUE", "FALSE"):
            return t("report.yes") if upper == "TRUE" else t("report.no")
    if feature.type == "enum":
        key = f"feat.v.{value}"
        words = t(key)
        return words if words != key else value
    return value


@dataclass
class Values:
    """What the account has: ``effective`` (with the class of service applied) and
    ``own`` (set on the account itself)."""

    effective: dict[str, list[str]] = field(default_factory=dict)
    own: dict[str, list[str]] = field(default_factory=dict)


def read(client: SoapClient, account: str) -> Values:
    attrs = ",".join(sorted(names()))
    out = Values()
    for apply_cos, target in ((1, out.effective), (0, out.own)):
        resp = client.call(
            "GetAccountRequest",
            api.NS_ADMIN,
            {
                "applyCos": apply_cos,
                "attrs": attrs,
                "account": {"by": "name", "_content": api.validate_email(account, "account")},
            },
        )
        target.update(api._account(resp.get("account")).attrs)
    return out
