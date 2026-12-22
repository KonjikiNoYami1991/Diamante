"""Unified quota (Carbonio 26.06+), read only: the REST "Storage Quota API".

Reference (1.0.0-BETA):
https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html

- ``GET /admin/quota/accounts/{accountId}``: ``total`` (``used``, ``computedLimit``,
  ``status``) and ``modules`` (``mailbox`` / ``files`` / ``wsc``, each ``used``).
- ``GET /admin/quota/cos/{cosId}``: ``computedLimit``.
- ``GET /admin/quota/config/domains/{domainId}``: ``limit``; 404 = no limit configured.

Signed in with the ``ZM_ADMIN_AUTH_TOKEN`` cookie. **Not documented**: the public port and
path prefix (a profile can give them, ``quota_api_url``; else the admin port and the
documented path as it is) and the unit of the numbers (shown as they are, with their
size "if in bytes"). Not yet verified on a real server. The API can also change limits:
Diamante does not."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from diamante.core.errors import TransportError
from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.core.values import human_size

MODULES = ("mailbox", "files", "wsc")
SOURCES = ("account", "cos", "domain", "global")
STATES = ("overquota", "overthreshold", "underquota")
Rows = list[tuple[str, str]]


@dataclass(frozen=True)
class Limit:
    unlimited: bool
    value: int | None = None
    source: str = ""


def _number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _section(data: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def _limit(data: Mapping[str, Any]) -> Limit | None:
    """``computedLimit``; the reference writes its words in both cases."""
    node = _section(data, "computedLimit")
    kind, source = str(node.get("type", "")).lower(), str(node.get("source") or "").lower()
    if kind == "unlimited":
        return Limit(True, source=source)
    value = _number(node.get("value"))
    return Limit(False, value, source) if kind == "limited" and value is not None else None


def number_words(value: int | None) -> str:
    """The number as the server gives it, and its size if the unit is the byte."""
    if value is None:
        return t("uquota.unknown")
    return t("uquota.number", n=value, size=human_size(value))


def _coded(prefix: str, value: str, known: tuple[str, ...]) -> str:
    return t(f"uquota.{prefix}.{value}") if value in known else value


def _limit_rows(limit: Limit | None) -> Rows:
    if limit is None:
        return [(t("uquota.limit"), t("uquota.unknown"))]
    shown = t("dom.unlimited") if limit.unlimited else number_words(limit.value)
    rows = [(t("uquota.limit"), shown)]
    if limit.source:
        rows.append((t("uquota.source"), _coded("source", limit.source, SOURCES)))
    return rows


def account_rows(client: SoapClient, account_id: str) -> Rows:
    data = _get(client, f"accounts/{quote(account_id, safe='')}")
    total, modules = _section(data, "total"), _section(data, "modules")
    if not total:
        raise TransportError(t("uquota.unexpected"))
    rows = _limit_rows(_limit(total))
    rows.append((t("uquota.used"), number_words(_number(total.get("used")))))
    state = str(total.get("status") or "").lower()
    if state:
        rows.append((t("uquota.state"), _coded("state", state, STATES)))
    for name in MODULES:
        if name in modules:
            used = _number(_section(modules, name).get("used"))
            rows.append((t(f"uquota.module.{name}"), number_words(used)))
    return rows


def cos_rows(client: SoapClient, cos_id: str) -> Rows:
    data = _get(client, f"cos/{quote(cos_id, safe='')}")
    if "computedLimit" not in data:
        raise TransportError(t("uquota.unexpected"))
    return _limit_rows(_limit(data))


def domain_rows(client: SoapClient, domain_id: str) -> Rows:
    data = _get(client, f"config/domains/{quote(domain_id, safe='')}", missing_ok=True)
    if data is None:  # also what a server without this API at this address answers
        return [(t("uquota.cap"), t("uquota.no_cap"))]
    if "limit" not in data:
        raise TransportError(t("uquota.unexpected"))
    return [(t("uquota.cap"), number_words(_number(data["limit"])))]


def _get(client: SoapClient, path: str, *, missing_ok: bool = False) -> Any:
    base = client.profile.quota_base_url
    return client.get_json(f"{base}/admin/quota/{path}", missing_ok=missing_ok)
