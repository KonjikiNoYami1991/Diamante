"""Secret redaction for logs, error messages and debug views.

Every value shown to a user or written to a log must go through :func:`redact`.
"""

from __future__ import annotations

import logging
import re
from typing import Any

MASK = "***REDACTED***"

SENSITIVE_KEYS = frozenset(
    {
        "authtoken",
        "password",
        "newpassword",
        "oldpassword",
        "csrftoken",
        "cookie",
        "set-cookie",
        "authorization",
        "x-zimbra-csrf-token",
        "jwttoken",
        "recoverycode",
        "preauth",
        "privkey",
    }
)

# Directory attributes that hold a secret (the bind password of an external LDAP, a
# pre-authentication key…): masked wherever attributes are logged or listed raw.
_SECRET_ATTR = re.compile(r"(Password|Secret|PrivateKey|TokenKey|PreAuthKey|Credentials)$")


def is_secret_attr(name: object) -> bool:
    return isinstance(name, str) and bool(_SECRET_ATTR.search(name))


def shown_attr(name: str, values: list[str]) -> str:
    """The values of an attribute for a raw "all attributes" view."""
    return MASK if is_secret_attr(name) and any(values) else ", ".join(values)


# Patterns for secrets embedded in free text (serialized JSON, headers, cookies).
_TEXT_PATTERNS = [
    # "authToken": [{"_content": "x"}]  /  "password": {"_content": "x"}  (before the plain form)
    re.compile(
        r"""(?P<k>["'](?:authToken|password|csrfToken|jwtToken)["']\s*:\s*\[?\s*\{\s*"""
        r"""["']_content["']\s*:\s*)(?P<q>["'])(?P<v>[^"']*)(?P=q)""",
        re.IGNORECASE,
    ),
    # "authToken": "x"  /  "password":"x"  /  'csrfToken': 'x'  /  password=x
    re.compile(
        r"""(?P<k>["']?(?:authToken|password|csrfToken|jwtToken|recoveryCode)["']?\s*[:=]\s*)"""
        r"""(?P<q>["']?)(?P<v>[^"',}\s\[{][^"',}\s]*)(?P=q)""",
        re.IGNORECASE,
    ),
    # {"n": "zimbraAuthLdapSearchBindPassword", "_content": "x"} (an attribute element)
    re.compile(
        r"""(?P<k>["']n["']\s*:\s*["']\w*(?:Password|Secret|PrivateKey|TokenKey|PreAuthKey"""
        r"""|Credentials)["']\s*,\s*["']_content["']\s*:\s*)(?P<q>["'])(?P<v>[^"']*)(?P=q)"""
    ),
    # a PEM private key anywhere in a text (also inside serialized JSON)
    re.compile(
        r"(?P<k>)(?P<q>)(?P<v>-----BEGIN [A-Z ]*PRIVATE KEY-----.*?"
        r"-----END [A-Z ]*PRIVATE KEY-----)",
        re.DOTALL,
    ),
    # "privkey": "x" (VerifyCertKey)
    re.compile(r"""(?P<k>["']privkey["']\s*:\s*)(?P<q>["'])(?P<v>[^"']*)(?P=q)"""),
    # Authorization: Bearer x
    re.compile(r"(?P<k>Authorization\s*:\s*)(?P<q>)(?P<v>[^\r\n]+)", re.IGNORECASE),
    # Cookie / Set-Cookie headers
    re.compile(r"(?P<k>(?:Set-)?Cookie\s*:\s*)(?P<q>)(?P<v>[^\r\n]+)", re.IGNORECASE),
    # ZM_AUTH_TOKEN=x / ZM_ADMIN_AUTH_TOKEN=x
    re.compile(r"(?P<k>ZM_(?:ADMIN_)?AUTH_TOKEN=)(?P<q>)(?P<v>[^;\s]+)", re.IGNORECASE),
]


def _redact_text(text: str) -> str:
    for pattern in _TEXT_PATTERNS:
        text = pattern.sub(lambda m: f"{m.group('k')}{m.group('q')}{MASK}{m.group('q')}", text)
    return text


def redact(value: Any) -> Any:
    """Return a copy of ``value`` with every secret masked.

    Dicts are masked by key (case-insensitive), strings by pattern; lists and tuples
    are walked recursively. Other values are returned unchanged.
    """
    if isinstance(value, dict):
        if "_content" in value and is_secret_attr(value.get("n")):  # an ``a`` element
            return {k: (MASK if k == "_content" else redact(v)) for k, v in value.items()}
        return {
            k: (MASK if isinstance(k, str) and k.lower() in SENSITIVE_KEYS else redact(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, tuple):
        return tuple(redact(v) for v in value)
    if isinstance(value, str):
        return _redact_text(value)
    return value


class RedactingFilter(logging.Filter):
    """Logging filter that redacts the message and its arguments."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # malformed format args: keep the raw template only
            message = str(record.msg)
        record.msg = _redact_text(message)
        record.args = None
        return True


def install_log_redaction(logger: logging.Logger | None = None) -> None:
    """Attach :class:`RedactingFilter` to ``logger`` (default: root) and its handlers."""
    target = logger or logging.getLogger()
    if not any(isinstance(f, RedactingFilter) for f in target.filters):
        target.addFilter(RedactingFilter())
    for handler in target.handlers:
        if not any(isinstance(f, RedactingFilter) for f in handler.filters):
            handler.addFilter(RedactingFilter())
