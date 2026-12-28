"""TLS verification modes per profile."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from diamante.core.errors import ConfigError
from diamante.core.i18n import tr


class TlsMode(StrEnum):
    VERIFY = "verify"
    CA_BUNDLE = "ca_bundle"
    INSECURE = "insecure"


def requests_verify(mode: TlsMode | str, ca_bundle_path: str | None = None) -> bool | str:
    """Translate a TLS mode into the ``verify`` argument of ``requests``."""
    mode = TlsMode(mode)
    if mode is TlsMode.VERIFY:
        return True
    if mode is TlsMode.INSECURE:
        return False
    if not ca_bundle_path:
        raise ConfigError(tr("TLS mode 'ca_bundle' requires a CA bundle path"))
    path = Path(ca_bundle_path).expanduser()
    if not path.is_file():
        raise ConfigError(tr("CA bundle not found: {path}", path=path))
    return str(path)


def is_insecure(mode: TlsMode | str) -> bool:
    return TlsMode(mode) is TlsMode.INSECURE
