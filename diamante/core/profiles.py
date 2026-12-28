"""Connection profiles: pydantic models, CRUD, import/export without secrets."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from diamante.core import paths
from diamante.core.errors import ConfigError
from diamante.core.i18n import tr
from diamante.core.redact import SENSITIVE_KEYS
from diamante.core.tls import TlsMode

SCHEMA_VERSION = 1
EXPORT_KIND = "diamante-profiles"

# Suggestions shown in "new profile" forms only; every value stays editable.
SUGGESTED_USER_PORT = 443
SUGGESTED_ADMIN_PORT = 6071
ALTERNATIVE_ADMIN_PORT = 7071
SUGGESTED_TIMEOUT = 30.0

LANGUAGES = ("it", "en")
THEMES = ("light", "dark", "high_contrast", "system")
_SELECTOR = re.compile(r"^[a-z0-9]([a-z0-9_-]{0,62})(\.[a-z0-9_-]{1,63})*$")
_DOMAIN = re.compile(r"^[a-z0-9]([a-z0-9-]{0,62})(\.[a-z0-9-]{1,63})+$")


class Thresholds(BaseModel):
    """Monitoring thresholds (used from M1 on)."""

    model_config = ConfigDict(extra="forbid")

    quota_warn_pct: float = Field(85.0, ge=0, le=100)
    quota_crit_pct: float = Field(95.0, ge=0, le=100)
    queue_warn: int = Field(100, ge=0)
    queue_crit: int = Field(500, ge=0)
    # Doctor (M13): days
    cert_warn_days: int = Field(30, ge=0, le=3650)
    cert_crit_days: int = Field(7, ge=0, le=3650)
    expiry_warn_days: int = Field(14, ge=0, le=3650)
    autoreply_days: int = Field(60, ge=1, le=3650)
    never_used_days: int = Field(30, ge=1, le=3650)
    admin_inactive_days: int = Field(90, ge=1, le=3650)
    # History (M14): days before a mailbox is estimated full
    forecast_warn_days: int = Field(30, ge=0, le=3650)
    forecast_crit_days: int = Field(7, ge=0, le=3650)
    # Logins and lockouts (M17g): user inactive for N days; locked-out accounts
    inactive_days: int = Field(90, ge=1, le=3650)
    lockout_warn: int = Field(1, ge=0)
    lockout_crit: int = Field(10, ge=0)
    # Domains (M17h): use of a domain's maximum number of accounts (percent)
    domain_limit_warn_pct: int = Field(85, ge=0, le=100)
    domain_limit_crit_pct: int = Field(95, ge=0, le=100)

    @model_validator(mode="after")
    def _ordered(self) -> Thresholds:
        if self.quota_warn_pct > self.quota_crit_pct:
            raise ValueError(tr("quota_warn_pct must be <= quota_crit_pct"))
        if self.queue_warn > self.queue_crit:
            raise ValueError(tr("queue_warn must be <= queue_crit"))
        if self.cert_crit_days > self.cert_warn_days:
            raise ValueError(tr("cert_crit_days must be <= cert_warn_days"))
        if self.forecast_crit_days > self.forecast_warn_days:
            raise ValueError(tr("forecast_crit_days must be <= forecast_warn_days"))
        if self.lockout_warn > self.lockout_crit:
            raise ValueError(tr("lockout_warn must be <= lockout_crit"))
        if self.domain_limit_warn_pct > self.domain_limit_crit_pct:
            raise ValueError(tr("domain_limit_warn_pct must be <= domain_limit_crit_pct"))
        return self


def role_fields(
    role: str, domains: list[str] | tuple[str, ...] = (), all_domains: bool = False
) -> dict[str, Any]:
    """Profile fields set by a role detection; ``use_admin`` follows the role.
    ``all_domains``: a delegated admin with rights on every domain (no domain limit)."""
    return {
        "detected_role": role,
        "use_admin": role != "user",
        "role_checked_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "role_domains": sorted({d.lower() for d in domains}) if role == "delegated" else [],
        "role_all_domains": role == "delegated" and all_domains,
    }


class Profile(BaseModel):
    """A saved connection to a Carbonio server. Never contains secrets."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = Field(min_length=1, max_length=80)
    host: str = Field(min_length=1, max_length=253)
    user_port: int = Field(ge=1, le=65535)
    admin_port: int = Field(ge=1, le=65535)
    use_admin: bool = True
    username: str = Field(min_length=1, max_length=320)
    tls_mode: TlsMode = TlsMode.VERIFY
    ca_bundle_path: str | None = None
    timeout: float = Field(SUGGESTED_TIMEOUT, gt=0, le=600)
    write_mode_enabled: bool = False
    enabled_modules: list[str] = Field(default_factory=lambda: ["health"])
    language: str = "it"
    theme: str = "dark"
    thresholds: Thresholds = Field(default_factory=Thresholds)
    report_output_folder: str | None = None
    # DKIM selectors to check: "selector" (every domain) or "domain:selector"
    dkim_selectors: list[str] = Field(default_factory=list)
    # DNS servers (IP addresses) for the Doctor's DNS checks; empty = this computer's DNS
    dns_servers: list[str] = Field(default_factory=list)
    # address of the Storage Quota API (unified quota); None = the admin port
    quota_api_url: str | None = None
    # local history of health measures: rows older than this are pruned
    history_days: int = Field(400, ge=1, le=3660)
    # role found by the last detection (diamante.core.role); use_admin follows it
    detected_role: Literal["global", "delegated", "user"] | None = None
    role_checked_at: str | None = None  # ISO 8601, UTC
    role_domains: list[str] = Field(default_factory=list)  # delegated admin's domains
    role_all_domains: bool = False  # delegated admin with rights on every domain

    def with_role(
        self, role: str, domains: list[str] | tuple[str, ...] = (), all_domains: bool = False
    ) -> Profile:
        """Copy with the detected role applied: ``use_admin`` follows the role."""
        return self.model_copy(update=role_fields(role, domains, all_domains))

    @field_validator("name", "username")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError(tr("must not be empty"))
        return value

    @field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        value = value.strip().lower()
        for prefix in ("https://", "http://"):
            if value.startswith(prefix):
                value = value[len(prefix) :]
        value = value.rstrip("/")
        bracketed_ipv6 = value.startswith("[") and value.endswith("]")
        if not value or "/" in value or " " in value or (":" in value and not bracketed_ipv6):
            raise ValueError(tr("host must be a bare hostname or IP (no scheme, port or path)"))
        return value

    @field_validator("dkim_selectors")
    @classmethod
    def _selectors(cls, values: list[str]) -> list[str]:
        out = []
        for raw in values:
            value = raw.strip().lower()
            if not value:
                continue
            domain, _, selector = value.rpartition(":")
            if not _SELECTOR.match(selector) or (domain and not _DOMAIN.match(domain)):
                raise ValueError(
                    tr("invalid DKIM selector: {raw!r} (use selector or domain:selector)", raw=raw)
                )
            if value not in out:
                out.append(value)
        return out

    @field_validator("dns_servers")
    @classmethod
    def _dns_servers(cls, values: list[str]) -> list[str]:
        out = []
        for raw in values:
            value = raw.strip()
            if not value:
                continue
            try:
                value = str(ipaddress.ip_address(value))
            except ValueError:
                raise ValueError(
                    tr("invalid DNS server: {raw!r} (use an IP address)", raw=raw)
                ) from None
            if value not in out:
                out.append(value)
        return out

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        if value not in LANGUAGES:
            raise ValueError(tr("language must be one of {languages}", languages=LANGUAGES))
        return value

    @field_validator("theme")
    @classmethod
    def _theme(cls, value: str) -> str:
        if value not in THEMES:
            raise ValueError(tr("theme must be one of {themes}", themes=THEMES))
        return value

    @model_validator(mode="after")
    def _ca_bundle(self) -> Profile:
        if self.tls_mode is TlsMode.CA_BUNDLE and not self.ca_bundle_path:
            raise ValueError(tr("tls_mode 'ca_bundle' requires ca_bundle_path"))
        return self

    @model_validator(mode="after")
    def _quota_api(self) -> Profile:
        if self.quota_api_url:  # the token is sent there: only to the profile's host
            try:
                parts = urlsplit(self.quota_api_url)
                host, _port = (parts.hostname or "").lower(), parts.port
            except ValueError:
                host = ""
            extra = not host or parts.query or parts.fragment or parts.username
            if extra or parts.scheme != "https" or host != self.host.strip("[]"):
                raise ValueError(tr("quota_api_url must be https:// on the profile's own host"))
        return self

    @property
    def quota_base_url(self) -> str:
        url = self.quota_api_url or f"https://{self.host}:{self.admin_port}"
        return url.rstrip("/")

    @property
    def user_url(self) -> str:
        port = "" if self.user_port == 443 else f":{self.user_port}"
        return f"https://{self.host}{port}/service/soap"

    @property
    def admin_url(self) -> str:
        return f"https://{self.host}:{self.admin_port}/service/admin/soap"


def _find_secret_keys(data: Any, where: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            path = f"{where}.{key}" if where else str(key)
            if isinstance(key, str) and key.lower() in SENSITIVE_KEYS:
                found.append(path)
            found.extend(_find_secret_keys(value, path))
    elif isinstance(data, list):
        for i, value in enumerate(data):
            found.extend(_find_secret_keys(value, f"{where}[{i}]"))
    return found


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class ProfileStore:
    """Load/save profiles from a JSON file (default: the user config dir)."""

    def __init__(self, path: Path | None = None, *, autoload: bool = True) -> None:
        self.path = path or paths.profiles_file()
        self._profiles: dict[str, Profile] = {}
        if autoload:
            self.load()

    # -- persistence -------------------------------------------------------
    def load(self) -> None:
        self._profiles = {}
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(
                tr("Cannot read profiles file {path}: {exc}", path=self.path, exc=exc)
            ) from exc
        for item in self._validate_document(raw):
            self._profiles[item.id] = item

    def save(self) -> None:
        atomic_write_json(self.path, self._document(self.all()))

    @staticmethod
    def _document(profiles: list[Profile]) -> dict[str, Any]:
        return {
            "kind": EXPORT_KIND,
            "schema_version": SCHEMA_VERSION,
            "profiles": [p.model_dump(mode="json") for p in profiles],
        }

    @staticmethod
    def _validate_document(raw: Any) -> list[Profile]:
        if not isinstance(raw, dict) or raw.get("kind") != EXPORT_KIND:
            raise ConfigError(tr("Not a Diamante profiles file"))
        version = raw.get("schema_version")
        if version != SCHEMA_VERSION:
            raise ConfigError(tr("Unsupported profiles schema version: {version}", version=version))
        secrets = _find_secret_keys(raw)
        if secrets:
            raise ConfigError(
                tr("Profiles file contains secret fields, refusing to load: ") + ", ".join(secrets)
            )
        items = raw.get("profiles")
        if not isinstance(items, list):
            raise ConfigError(tr("Profiles file has no 'profiles' list"))
        try:
            return [Profile.model_validate(item) for item in items]
        except ValidationError as exc:
            raise ConfigError(tr("Invalid profile: {exc}", exc=exc)) from exc

    # -- CRUD --------------------------------------------------------------
    def all(self) -> list[Profile]:
        return sorted(self._profiles.values(), key=lambda p: p.name.lower())

    def get(self, name_or_id: str) -> Profile:
        if name_or_id in self._profiles:
            return self._profiles[name_or_id]
        for profile in self._profiles.values():
            if profile.name.lower() == name_or_id.lower():
                return profile
        raise ConfigError(tr("Profile not found: {name_or_id}", name_or_id=name_or_id))

    def exists(self, name: str) -> bool:
        return any(p.name.lower() == name.lower() for p in self._profiles.values())

    def add(self, profile: Profile) -> Profile:
        if self.exists(profile.name):
            raise ConfigError(tr("A profile named '{name}' already exists", name=profile.name))
        self._profiles[profile.id] = profile
        self.save()
        return profile

    def update(self, profile: Profile) -> Profile:
        if profile.id not in self._profiles:
            raise ConfigError(tr("Profile not found: {id}", id=profile.id))
        clash = [
            p
            for p in self._profiles.values()
            if p.id != profile.id and p.name.lower() == profile.name.lower()
        ]
        if clash:
            raise ConfigError(tr("A profile named '{name}' already exists", name=profile.name))
        self._profiles[profile.id] = profile
        self.save()
        return profile

    def remove(self, name_or_id: str) -> Profile:
        profile = self.get(name_or_id)
        del self._profiles[profile.id]
        self.save()
        return profile

    # -- import / export ---------------------------------------------------
    def export_to(self, dest: Path, names: list[str] | None = None) -> int:
        profiles = [self.get(n) for n in names] if names else self.all()
        atomic_write_json(dest, self._document(profiles))
        return len(profiles)

    def import_from(self, src: Path, *, overwrite: bool = False) -> list[Profile]:
        try:
            raw = json.loads(Path(src).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(tr("Cannot read {src}: {exc}", src=src, exc=exc)) from exc
        imported: list[Profile] = []
        for profile in self._validate_document(raw):
            if self.exists(profile.name):
                if not overwrite:
                    raise ConfigError(
                        tr("A profile named '{name}' already exists", name=profile.name)
                    )
                old = self.get(profile.name)
                profile = profile.model_copy(update={"id": old.id})
            elif profile.id in self._profiles:
                profile = profile.model_copy(update={"id": str(uuid.uuid4())})
            self._profiles[profile.id] = profile
            imported.append(profile)
        self.save()
        return imported
