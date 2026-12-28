"""AuthRequest builders and response parsing.

References (Carbonio SOAP API reference):
- urn:zimbraAccount AuthRequest: ``account{by,_content}``, ``password``;
  response ``authToken``, ``lifetime`` (milliseconds), optional ``csrfToken``.
- urn:zimbraAdmin AuthRequest: ``account{by}`` or ``name``, ``password``;
  response ``authToken``, ``lifetime``, optional ``csrfToken``.

``csrfTokenSecured`` is not requested: the token travels in the SOAP header, not
in a browser cookie. Two-factor authentication is not supported yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from diamante.core.errors import ServiceFault
from diamante.core.i18n import tr

NS_ACCOUNT = "urn:zimbraAccount"
NS_ADMIN = "urn:zimbraAdmin"
NS_MAIL = "urn:zimbraMail"


@dataclass(frozen=True, repr=False)
class AuthResult:
    auth_token: str
    lifetime_ms: int
    csrf_token: str | None = None

    def __repr__(self) -> str:  # never expose the token
        return (
            f"AuthResult(lifetime_ms={self.lifetime_ms}, csrf={'yes' if self.csrf_token else 'no'})"
        )


def account_auth_body(username: str, password: str) -> dict[str, Any]:
    return {
        "_jsns": NS_ACCOUNT,
        "account": {"by": "name", "_content": username},
        "password": password,
    }


def admin_auth_body(username: str, password: str) -> dict[str, Any]:
    return {
        "_jsns": NS_ADMIN,
        "account": {"by": "name", "_content": username},
        "password": password,
    }


def scalar(value: Any) -> Any:
    """Unwrap JSON SOAP values that may be ``x``, ``{"_content": x}`` or ``[{"_content": x}]``."""
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        value = value.get("_content")
    return value


def parse_auth_response(body: dict[str, Any]) -> AuthResult:
    token = scalar(body.get("authToken"))
    if not token:
        raise ServiceFault("", tr("AuthResponse without authToken"))
    lifetime = scalar(body.get("lifetime"))
    try:
        lifetime_ms = int(lifetime) if lifetime is not None else 0
    except (TypeError, ValueError):
        lifetime_ms = 0
    csrf = scalar(body.get("csrfToken"))
    return AuthResult(auth_token=str(token), lifetime_ms=lifetime_ms, csrf_token=csrf or None)
