"""Global configuration and servers (urn:zimbraAdmin, API reference 4.36.3).

- ``GetAllConfig``: every attribute set on the global configuration.
- ``GetAllServers``: the servers (id and name are used here).
- ``GetServer`` with ``applyConfig`` 1: the server's values with "certain unset attrs"
  taken from the global configuration; with 0 only the attributes set on the server.
- ``ModifyConfig`` / ``ModifyServer``: ``a`` elements; "an empty attribute value
  removes the specified attr" (ModifyConfig page), so a server then follows the global
  configuration again.

Only attributes of the catalogue (``config.json``) can be changed, and only where
the official attribute table says they may be set (global configuration, server). Not
yet verified on a real server."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from diamante.core.attrcat import Attr, Values, load
from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_list, attrs_dict

CATALOG = Path(__file__).with_name("config.json")
GLOBAL = "global"
SERVER = "server"


def catalog() -> tuple[Attr, ...]:
    return load(CATALOG, "cfg")


@cache
def names(scope: str) -> frozenset[str]:
    """Attributes that may be set on the global configuration or on a server."""
    return frozenset(a.name for a in catalog() if scope in a.scope)


@dataclass(frozen=True)
class Server:
    id: str
    name: str


def list_servers(client: SoapClient) -> list[Server]:
    resp = client.call("GetAllServersRequest", NS_ADMIN)
    found = [
        Server(str(s["id"]), str(s["name"]))
        for s in as_list(resp.get("server"))
        if isinstance(s, dict) and s.get("id") and s.get("name")
    ]
    return sorted(found, key=lambda s: s.name)


def read_global(client: SoapClient) -> Values:
    attrs = attrs_dict(client.call("GetAllConfigRequest", NS_ADMIN))
    return Values(effective=dict(attrs), own=dict(attrs))


def read_server(client: SoapClient, server_id: str) -> Values:
    out = Values()
    for apply, target in ((1, out.effective), (0, out.own)):
        resp = client.call(
            "GetServerRequest",
            NS_ADMIN,
            {"applyConfig": apply, "server": {"by": "id", "_content": server_id}},
        )
        node = next((s for s in as_list(resp.get("server")) if isinstance(s, dict)), {})
        target.update(attrs_dict(node))
    return out


def _elements(attrs: dict[str, list[str]], scope: str) -> list[dict[str, str]]:
    """{name: [values]} -> ``a`` elements; ``[]`` removes the attribute."""
    allowed = names(scope)
    out = []
    for name, values in attrs.items():
        if name not in allowed:
            raise ValueError(tr("Attribute not editable with Diamante here: {name}", name=name))
        for v in values or [""]:
            out.append({"n": name, "_content": v})
    return out


def modify_config(client: SoapClient, attrs: dict[str, list[str]]) -> None:
    if not attrs:
        raise ValueError(tr("Nothing to modify."))
    client.call("ModifyConfigRequest", NS_ADMIN, {"a": _elements(attrs, GLOBAL)}, idempotent=False)


def modify_server(client: SoapClient, server_id: str, attrs: dict[str, list[str]]) -> None:
    if not attrs:
        raise ValueError(tr("Nothing to modify."))
    client.call(
        "ModifyServerRequest",
        NS_ADMIN,
        {"id": server_id, "a": _elements(attrs, SERVER)},
        idempotent=False,
    )
