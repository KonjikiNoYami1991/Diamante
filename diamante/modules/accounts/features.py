"""Every setting of an account or of a class of service: features and preferences
(``zimbraFeature*``, ``zimbraPref*``, ``carbonio*``), profile data, delivery, password,
session, retention, mobile and other policies. The catalogue is ``features.json``
(built by ``tools/attr_catalog.py`` from the official table of directory attributes)
with labels and values in words; ``scope`` says whether an attribute may be set on an
account, on a class of service or on both. What another form of the card edits is not
in that scope.

An account either sets a value itself or inherits it from its class of service
(GetAccount with ``applyCos`` 1 gives the value in effect, with 0 only the account's
own). Removing the account's value (an empty value in ModifyAccount) goes back to the
class of service."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from diamante.core.attrcat import Attr, Values, load
from diamante.core.soap import SoapClient
from diamante.modules.accounts import api

CATALOG = Path(__file__).with_name("features.json")
Feature = Attr

ACCOUNT = "account"
COS = "cos"

__all__ = [
    "ACCOUNT",
    "CATALOG",
    "COS",
    "Feature",
    "Values",
    "catalog",
    "groups",
    "names",
    "read",
    "value_words",
]


@cache
def catalog(scope: str = ACCOUNT) -> tuple[Attr, ...]:
    """The settings of an account (default) or of a class of service."""
    return tuple(a for a in load(CATALOG, "feat") if scope in a.scope)


@cache
def names(scope: str = ACCOUNT) -> frozenset[str]:
    return frozenset(f.name for f in catalog(scope))


def groups() -> list[str]:
    return list(dict.fromkeys(f.group for f in catalog()))


def value_words(feature: Attr, value: str) -> str:
    """A value in words: Yes/No, the meaning of an enum value, or the value itself."""
    return feature.words(value)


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
