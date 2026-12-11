"""The "Test connection" check: authenticate, then read the server version.

- admin profile: admin AuthRequest + urn:zimbraAdmin GetVersionInfoRequest;
- with ``with_role``: the role is detected first (``diamante.core.role``);
- user profile: account AuthRequest + urn:zimbraAccount GetVersionInfoRequest, falling
  back to GetInfoRequest(sections="mbox") when the server does not expose its version
  (``zimbraSoapExposeVersion`` FALSE makes GetVersionInfo fault).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

import requests

from diamante.core.auth import NS_ACCOUNT, NS_ADMIN, scalar
from diamante.core.errors import DiamanteError, ServiceFault, error_kind
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.role import RoleReport, detect_role
from diamante.core.soap import SoapClient


@dataclass(frozen=True)
class ConnectionReport:
    ok: bool
    mode: str  # "admin" | "user"
    message: str
    error_kind: str | None = None  # auth | tls | network | permission | 2fa | config | server
    version: str | None = None
    release: str | None = None
    build_date: str | None = None
    server_host: str | None = None
    account: str | None = None
    role: RoleReport | None = None  # set when the role was detected first


def _info(response: dict) -> dict:
    info = response.get("info")
    if isinstance(info, list):
        info = info[0] if info else {}
    return info if isinstance(info, dict) else {}


def check_connection(
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    session: requests.Session | None = None,
    with_role: bool = False,
) -> ConnectionReport:
    """Authenticate and read the version. With ``with_role`` the account's role is
    detected first (:func:`diamante.core.role.detect_role`) and decides the login used:
    admin for global and delegated admins, user otherwise."""
    if with_role:
        found = detect_role(profile, password_provider)
        if not found.ok or found.role is None:
            return ConnectionReport(
                ok=False,
                mode="admin" if profile.use_admin else "user",
                message=found.message,
                error_kind=found.error_kind,
                role=found,
            )
        profile = profile.model_copy(update={"use_admin": found.role.is_admin})
        report = check_connection(profile, password_provider, session=session)
        return replace(report, role=found)
    mode = "admin" if profile.use_admin else "user"
    try:
        with SoapClient(profile, password_provider, session=session, retries=0) as client:
            client.login()
            if profile.use_admin:
                info = _info(client.call("GetVersionInfoRequest", NS_ADMIN))
                return ConnectionReport(
                    ok=True,
                    mode=mode,
                    message="OK",
                    version=info.get("version"),
                    release=info.get("release"),
                    build_date=info.get("buildDate"),
                    server_host=info.get("host"),
                    account=profile.username,
                )
            try:
                info = _info(client.call("GetVersionInfoRequest", NS_ACCOUNT))
                version = info.get("version")
                extra = {
                    "release": info.get("release"),
                    "build_date": info.get("buildDate"),
                    "server_host": info.get("host"),
                }
                account = profile.username
            except ServiceFault:
                data = client.call("GetInfoRequest", NS_ACCOUNT, {"sections": "mbox"})
                version = scalar(data.get("version"))
                account = scalar(data.get("name")) or profile.username
                extra = {}
            return ConnectionReport(
                ok=True, mode=mode, message="OK", version=version, account=account, **extra
            )
    except DiamanteError as exc:
        return ConnectionReport(
            ok=False, mode=mode, message=str(redact(str(exc))), error_kind=error_kind(exc)
        )
