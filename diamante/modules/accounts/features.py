"""Account features and preferences (``zimbraFeature*``, ``zimbraPref*``, ``carbonio*``):
the catalogue in ``features.json`` (built by ``tools/attr_catalog.py`` from the
attribute definitions of the Carbonio mailbox source) with labels and values in words.

An account either sets a value itself or inherits it from its class of service
(GetAccount with ``applyCos`` 1 gives the value in effect, with 0 only the account's
own). Removing the account's value (an empty value in ModifyAccount) goes back to the
class of service."""

from __future__ import annotations

from pathlib import Path

from diamante.core.attrcat import Attr, Values, load
from diamante.core.soap import SoapClient
from diamante.modules.accounts import api

CATALOG = Path(__file__).with_name("features.json")
Feature = Attr

__all__ = ["CATALOG", "Feature", "Values", "catalog", "groups", "names", "read", "value_words"]


def catalog() -> tuple[Attr, ...]:
    return load(CATALOG, "feat")


def names() -> frozenset[str]:
    return frozenset(f.name for f in catalog())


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
