"""Checks and address book of a domain (urn:zimbraAdmin, API reference 4.36.3).

- ``CheckAuthConfig``: try the external authentication (LDAP / Active Directory) with a
  user name and password. "zimbraAuthMech must be set to ldap/ad", "zimbraAuthLdapURL
  must be set", "either zimbraAuthLdapBindDn or zimbraAuthLdapSearchFilter must be
  set". Answer: ``code``, ``message``, ``bindDn``.
- ``CheckGalConfig``: try the external address book with a search. "zimbraGalMode must
  be set to ldap, even if you eventually want to set it to both"; ``action`` search.
  Answer: ``code``, ``message``, the contacts found (``cn``).
- ``GetDomainCert``: the certificate of a domain (``domain`` = its id): subject, issuer,
  validity, alternative names.
- GAL synchronisation accounts: the domain names them in ``zimbraGalAccountId``;
  ``GetDataSources`` gives the data sources of one, ``CreateGalSyncAccount`` creates
  one ("server is a required parameter"), ``SyncGalAccount`` reads the address book
  again (``fullSync`` also resolves deleted contacts), ``DeleteGalSyncAccount``
  "removes its zimbraGalAccountId from the domain, then deletes the account".

Only the attributes the pages of the two checks list are sent, with the values set on
the domain. The bind password of the external directory is the one the server returns
with the domain, or one typed for the check; it is kept in memory for the request only,
never shown, logged or saved (``core/redact.py`` masks it). The value of ``by`` of a
data source in SyncGalAccount is not listed on its page: ``name`` is used.
Not yet verified on a real server."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from diamante.core.auth import NS_ADMIN
from diamante.core.errors import DiamanteError
from diamante.core.soap import SoapClient
from diamante.core.values import as_list, attrs_dict, first
from diamante.modules.accounts.api import validate_email
from diamante.modules.domains.api import Domain, validate_domain_name

AUTH_MECHS = ("ldap", "ad")
AUTH_PASSWORD = "zimbraAuthLdapSearchBindPassword"  # noqa: S105 (an attribute name)
AUTH_ATTRS = (
    "zimbraAuthMech",
    "zimbraAuthLdapURL",
    "zimbraAuthLdapBindDn",
    "zimbraAuthLdapSearchFilter",
    "zimbraAuthLdapSearchBase",
    "zimbraAuthLdapSearchBindDn",
)
GAL_PASSWORD = "zimbraGalLdapBindPassword"  # noqa: S105 (an attribute name)
GAL_ATTRS = (
    "zimbraGalLdapURL",
    "zimbraGalLdapSearchBase",
    "zimbraGalLdapFilter",
    "zimbraGalLdapAuthMech",
    "zimbraGalLdapBindDn",
    "zimbraGalLdapKerberos5Principal",
    "zimbraGalLdapKerberos5Keytab",
    "zimbraGalAutoCompleteLdapFilter",
    "zimbraGalTokenizeAutoCompleteKey",
    "zimbraGalTokenizeSearchKey",
)
GAL_TYPES = ("zimbra", "ldap", "both")
OK = "check.OK"
CONTACT_FIELDS = ("fullName", "email", "company", "workPhone")


class NotConfigured(ValueError):
    """The domain lacks a setting the check needs; ``reason`` is a locale key."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _text(resp: dict[str, Any], key: str) -> str:
    """The text of a child element, however the JSON gives it."""
    for node in as_list(resp.get(key)):
        if isinstance(node, dict):
            return str(node.get("_content", ""))
        if node is not None:
            return str(node)
    return ""


def _elements(attrs: dict[str, list[str]], names: tuple[str, ...]) -> list[dict[str, str]]:
    return [{"n": n, "_content": v} for n in names for v in attrs.get(n, []) if v != ""]


@dataclass(frozen=True)
class AuthCheck:
    code: str
    message: str
    bind_dn: str

    @property
    def ok(self) -> bool:
        return self.code == OK


def auth_problem(domain: Domain) -> str | None:
    """Why the authentication of ``domain`` cannot be tried (a locale key), or None."""
    if (domain.get("zimbraAuthMech") or "") not in AUTH_MECHS:
        return "dir.auth.need_mech"
    if not domain.get("zimbraAuthLdapURL"):
        return "dir.auth.need_url"
    if not (domain.get("zimbraAuthLdapBindDn") or domain.get("zimbraAuthLdapSearchFilter")):
        return "dir.auth.need_dn"
    return None


def check_auth(
    client: SoapClient, domain: Domain, name: str, password: str, bind_password: str = ""
) -> AuthCheck:
    problem = auth_problem(domain)
    if problem:
        raise NotConfigured(problem)
    if not name.strip() or not password:
        raise ValueError("A user name and a password are needed.")
    elements = _elements(domain.attrs, AUTH_ATTRS)
    secret = bind_password or (first(domain.attrs, AUTH_PASSWORD) or "")
    if secret and domain.get("zimbraAuthLdapSearchFilter"):
        elements.append({"n": AUTH_PASSWORD, "_content": secret})
    resp = client.call(
        "CheckAuthConfigRequest",
        NS_ADMIN,
        {"name": name.strip(), "password": password, "a": elements},
    )
    return AuthCheck(_text(resp, "code"), _text(resp, "message"), _text(resp, "bindDn"))


@dataclass(frozen=True)
class GalCheck:
    code: str
    message: str
    contacts: list[dict[str, list[str]]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.code == OK


def gal_problem(domain: Domain) -> str | None:
    return None if domain.get("zimbraGalLdapURL") else "dir.gal.need_url"


def check_gal(
    client: SoapClient, domain: Domain, query: str, bind_password: str = "", limit: int = 10
) -> GalCheck:
    problem = gal_problem(domain)
    if problem:
        raise NotConfigured(problem)
    elements = [{"n": "zimbraGalMode", "_content": "ldap"}]
    elements += _elements(domain.attrs, GAL_ATTRS)
    secret = bind_password or (first(domain.attrs, GAL_PASSWORD) or "")
    if secret:
        elements.append({"n": GAL_PASSWORD, "_content": secret})
    resp = client.call(
        "CheckGalConfigRequest",
        NS_ADMIN,
        {
            "query": {"limit": limit, "_content": query.strip()},
            "action": {"_content": "search"},
            "a": elements,
        },
    )
    contacts = [attrs_dict(c) for c in as_list(resp.get("cn")) if isinstance(c, dict)]
    return GalCheck(_text(resp, "code"), _text(resp, "message"), contacts)


@dataclass(frozen=True)
class Cert:
    server: str
    type: str
    subject: str
    issuer: str
    not_before: str
    not_after: str
    alt_names: str


def domain_cert(client: SoapClient, domain_id: str) -> list[Cert]:
    resp = client.call("GetDomainCertRequest", NS_ADMIN, {"domain": domain_id})
    return [
        Cert(
            str(c.get("server", "")),
            str(c.get("type", "")),
            _text(c, "subject"),
            _text(c, "issuer"),
            _text(c, "notBefore"),
            _text(c, "notAfter"),
            _text(c, "SubjectAltName"),
        )
        for c in as_list(resp.get("cert"))
        if isinstance(c, dict)
    ]


# --------------------------------------------------------------- GAL sync accounts
@dataclass(frozen=True)
class GalSource:
    name: str
    id: str
    gal_type: str  # zimbraGalType of the data source: zimbra or ldap


@dataclass(frozen=True)
class GalAccount:
    id: str
    name: str
    host: str = ""
    sources: tuple[GalSource, ...] = ()
    error: str = ""  # why its data sources could not be read


def gal_accounts(client: SoapClient, domain: Domain) -> list[GalAccount]:
    """The GAL synchronisation accounts ``domain`` names, with their data sources."""
    out = []
    for account_id in domain.attrs.get("zimbraGalAccountId", []):
        try:
            resp = client.call(
                "GetAccountRequest",
                NS_ADMIN,
                {"attrs": "zimbraMailHost", "account": {"by": "id", "_content": account_id}},
            )
            node = next((a for a in as_list(resp.get("account")) if isinstance(a, dict)), {})
            sources = client.call("GetDataSourcesRequest", NS_ADMIN, {"id": account_id})
        except DiamanteError as exc:
            out.append(GalAccount(account_id, account_id, error=str(exc)))
            continue
        found = tuple(
            GalSource(
                str(s.get("name", "")),
                str(s.get("id", "")),
                first(attrs_dict(s), "zimbraGalType") or "",
            )
            for s in as_list(sources.get("dataSource"))
            if isinstance(s, dict) and s.get("type") == "gal"
        )
        out.append(
            GalAccount(
                account_id,
                str(node.get("name", account_id)),
                first(attrs_dict(node), "zimbraMailHost") or "",
                found,
            )
        )
    return out


def create_gal_account(
    client: SoapClient,
    domain: str,
    source_name: str,
    account: str,
    gal_type: str,
    server: str,
    folder: str = "",
) -> None:
    if gal_type not in GAL_TYPES:
        raise ValueError(f"Unknown GAL type: {gal_type}")
    if not source_name.strip() or not server.strip():
        raise ValueError("A data source name and a server are needed.")
    body: dict[str, Any] = {
        "name": source_name.strip(),
        "domain": validate_domain_name(domain),
        "type": gal_type,
        "server": server.strip(),
        "account": {"by": "name", "_content": validate_email(account, "account")},
    }
    if folder.strip():
        body["folder"] = folder.strip()
    client.call("CreateGalSyncAccountRequest", NS_ADMIN, body, idempotent=False)


def sync_gal_account(
    client: SoapClient, account_id: str, sources: list[str], *, reset: bool = False
) -> None:
    """A full synchronisation of the named data sources (``reset``: read everything
    again, "when there is a significant change in the configuration")."""
    if not sources:
        raise ValueError("No data source to synchronise.")
    spec = [
        {"by": "name", "fullSync": 1, **({"reset": 1} if reset else {}), "_content": name}
        for name in sources
    ]
    client.call(
        "SyncGalAccountRequest",
        NS_ADMIN,
        {"account": [{"id": account_id, "datasource": spec}]},
        idempotent=False,
    )


def delete_gal_account(client: SoapClient, account_id: str) -> None:
    client.call(
        "DeleteGalSyncAccountRequest",
        NS_ADMIN,
        {"account": {"by": "id", "_content": account_id}},
        idempotent=False,
    )
