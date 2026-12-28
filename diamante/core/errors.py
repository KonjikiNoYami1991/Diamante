"""Typed exceptions and SOAP fault parsing.

A SOAP fault in JSON format looks like::

    {"Body": {"Fault": {"Code": {"Value": "soap:Sender"},
                        "Reason": {"Text": "..."},
                        "Detail": {"Error": {"Code": "account.AUTH_FAILED", ...}}}}}

Only ``Fault.Detail.Error.Code`` and ``Fault.Reason.Text`` are used. The mapping of
codes to exception classes is best-effort: unknown codes become :class:`ServiceFault`.
"""

from __future__ import annotations

from typing import Any

from diamante.core.i18n import tr


class DiamanteError(Exception):
    """Base class for every error raised by Diamante."""


class ConfigError(DiamanteError):
    """Invalid or missing local configuration (profile, CA bundle, secret...)."""


class TransportError(DiamanteError):
    """Network-level failure: DNS, connection refused, timeout, non-SOAP HTTP error."""


class RequestTimeout(TransportError):
    """The server did not answer within the timeout (e.g. a long-poll that simply expired)."""


class TlsError(TransportError):
    """TLS handshake or certificate validation failure."""


class SoapFault(DiamanteError):
    """A SOAP fault returned by the server."""

    def __init__(self, code: str, reason: str, http_status: int | None = None) -> None:
        self.code = code
        self.reason = reason
        self.http_status = http_status
        super().__init__(f"{code}: {reason}" if code else reason)


class ServiceFault(SoapFault):
    """Any fault without a more specific class."""


class AuthFailed(SoapFault):
    """Wrong credentials, locked or closed account."""


class AuthExpired(SoapFault):
    """The auth token expired or is missing: re-authentication is needed."""


class PermissionDenied(SoapFault):
    """The authenticated account lacks the rights for this request."""


class NoSuchAccount(SoapFault):
    """The target account does not exist."""


class TwoFactorRequired(SoapFault):
    """The account requires two-factor authentication (not supported yet)."""


_CODE_MAP: dict[str, type[SoapFault]] = {
    "account.AUTH_FAILED": AuthFailed,
    "account.CHANGE_PASSWORD": AuthFailed,
    "account.MAINTENANCE_MODE": AuthFailed,
    "service.AUTH_EXPIRED": AuthExpired,
    "service.AUTH_REQUIRED": AuthExpired,
    "service.PERM_DENIED": PermissionDenied,
    "account.NO_SUCH_ACCOUNT": NoSuchAccount,
    "account.TWO_FACTOR_AUTH_REQUIRED": TwoFactorRequired,
    "account.TWO_FACTOR_SETUP_REQUIRED": TwoFactorRequired,
}

AUTH_RETRY_CODES = frozenset({"service.AUTH_EXPIRED", "service.AUTH_REQUIRED"})


def _dig(data: Any, *keys: str) -> Any:
    for key in keys:
        if isinstance(data, list):
            data = data[0] if data else None
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def _text(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("_content", "")
    if isinstance(value, list):
        value = value[0] if value else ""
        return _text(value)
    return "" if value is None else str(value)


def find_fault(envelope: Any) -> dict[str, Any] | None:
    """Return the ``Fault`` element of a JSON SOAP envelope, or None."""
    fault = _dig(envelope, "Body", "Fault")
    return fault if isinstance(fault, dict) else None


def fault_from_envelope(envelope: Any, http_status: int | None = None) -> SoapFault | None:
    """Build a typed exception from a JSON SOAP envelope, or None if it is not a fault."""
    fault = find_fault(envelope)
    if fault is None:
        return None
    code = _text(_dig(fault, "Detail", "Error", "Code"))
    reason = _text(_dig(fault, "Reason", "Text")) or tr("SOAP fault")
    cls = _CODE_MAP.get(code, ServiceFault)
    return cls(code, reason, http_status)


def error_kind(exc: Exception) -> str:
    """Short kind of an error, for messages: 2fa, auth, permission, tls, network, config,
    server."""
    if isinstance(exc, TwoFactorRequired):
        return "2fa"
    if isinstance(exc, AuthFailed):
        return "auth"
    if isinstance(exc, PermissionDenied):
        return "permission"
    if isinstance(exc, TlsError):
        return "tls"
    if isinstance(exc, TransportError):
        return "network"
    if isinstance(exc, ConfigError):
        return "config"
    return "server"
