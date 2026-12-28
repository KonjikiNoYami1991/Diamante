"""Logins and lockouts: reads (no change to Carbonio here).

Attributes (Carbonio attribute reference, data version 5.5.0):

- ``zimbraAccountStatus`` ``lockout``: set by the server after too many failed logins
  ("no login until lockout duration is over"); it cannot be set by an administrator.
- ``zimbraPasswordLockoutEnabled`` / ``MaxFailures`` / ``Duration`` /
  ``FailureLifetime``: the failed login policy, usually from the class of service.
  ``Duration`` 0 means "until an administrator unlocks it".
- ``zimbraPasswordLockoutFailureTime`` (multi gentime) and
  ``zimbraPasswordLockoutLockedTime`` (gentime): failed logins and lockout time.
- ``zimbraPasswordModifiedTime`` + ``zimbraPasswordMaxAge`` (days, 0 = never):
  password expiry.
- ``zimbraLastLogonTimestamp``: a rough estimate, updated at most every
  ``zimbraLastLogonTimestampFrequency``; ephemeral attribute.

Sessions: ``GetSessionsRequest`` (urn:zimbraAdmin) lists the soap, imap or admin
sessions of the server that answers; the unit of ``cd`` / ``ld`` is not documented and
is taken as milliseconds since the epoch.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from diamante.core.auth import NS_ADMIN
from diamante.core.errors import DiamanteError
from diamante.core.i18n import tr
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_int, as_list, attrs_dict, first, parse_gentime
from diamante.modules.audit_reports.api import search_accounts

LOGIN_ATTRS = (
    "zimbraAccountStatus",
    "zimbraIsAdminAccount",
    "zimbraIsDelegatedAdminAccount",
    "zimbraCreateTimestamp",
    "zimbraLastLogonTimestamp",
    "zimbraPasswordModifiedTime",
    "zimbraPasswordMaxAge",
    "zimbraPasswordMustChange",
    "zimbraPasswordLockoutEnabled",
    "zimbraPasswordLockoutMaxFailures",
    "zimbraPasswordLockoutDuration",
    "zimbraPasswordLockoutFailureLifetime",
    "zimbraPasswordLockoutFailureTime",
    "zimbraPasswordLockoutLockedTime",
)
SESSION_TYPES = ("soap", "imap", "admin")
SESSION_PAGE = 500
_DURATION = re.compile(r"^\s*(\d+)\s*(ms|[smhd])?\s*$")
_UNITS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_duration(value: str | None) -> timedelta | None:
    """Carbonio duration (``1h``, ``30m``, ``45s``, ``2d``, ``500ms``; plain digits are
    seconds) -> timedelta. None if missing or malformed."""
    if not value:
        return None
    m = _DURATION.match(value)
    if not m:
        return None
    return timedelta(seconds=int(m.group(1)) * _UNITS[m.group(2) or "s"])


@dataclass(frozen=True)
class LoginInfo:
    name: str
    id: str = ""
    status: str = ""
    admin: bool = False
    created: datetime | None = None
    last_logon: datetime | None = None
    password_changed: datetime | None = None
    password_max_age: int = 0  # days, 0 = never expires
    must_change: bool = False
    lockout_enabled: bool = False
    max_failures: int = 0
    lockout_duration: timedelta | None = None  # 0 = until an administrator unlocks it
    failures: tuple[datetime, ...] = ()
    locked_at: datetime | None = None

    @classmethod
    def from_attrs(cls, name: str, id_: str, attrs: dict[str, list[str]]) -> LoginInfo:
        failures = sorted(
            d
            for d in (parse_gentime(v) for v in attrs.get("zimbraPasswordLockoutFailureTime", []))
            if d is not None
        )
        return cls(
            name=name,
            id=id_,
            status=first(attrs, "zimbraAccountStatus") or "",
            admin=as_bool(first(attrs, "zimbraIsAdminAccount"))
            or as_bool(first(attrs, "zimbraIsDelegatedAdminAccount")),
            created=parse_gentime(first(attrs, "zimbraCreateTimestamp")),
            last_logon=parse_gentime(first(attrs, "zimbraLastLogonTimestamp")),
            password_changed=parse_gentime(first(attrs, "zimbraPasswordModifiedTime")),
            password_max_age=as_int(first(attrs, "zimbraPasswordMaxAge")),
            must_change=as_bool(first(attrs, "zimbraPasswordMustChange")),
            lockout_enabled=as_bool(first(attrs, "zimbraPasswordLockoutEnabled")),
            max_failures=as_int(first(attrs, "zimbraPasswordLockoutMaxFailures")),
            lockout_duration=parse_duration(first(attrs, "zimbraPasswordLockoutDuration")),
            failures=tuple(failures),
            locked_at=parse_gentime(first(attrs, "zimbraPasswordLockoutLockedTime")),
        )

    @property
    def password_expires(self) -> datetime | None:
        if self.password_max_age <= 0 or self.password_changed is None:
            return None
        return self.password_changed + timedelta(days=self.password_max_age)

    @property
    def locked_until(self) -> datetime | None:
        """End of the lockout; None if not locked or locked until an admin unlocks it."""
        if self.locked_at is None or not self.lockout_duration:
            return None
        return self.locked_at + self.lockout_duration

    def locked_out(self, now: datetime) -> bool:
        """Locked by failed logins and the lockout not over yet."""
        if self.status != "lockout":
            return False
        until = self.locked_until
        return until is None or until > now

    def lockout_over(self, now: datetime) -> bool:
        """Status still "lockout" but its duration has passed: the user can log in again
        (the status is cleared at the next successful login)."""
        return self.status == "lockout" and not self.locked_out(now)


def _days(delta: timedelta) -> int:
    return int(delta.total_seconds() // 86400)


@dataclass
class LoginReport:
    accounts: list[LoginInfo] = field(default_factory=list)

    def locked(self) -> list[LoginInfo]:
        """Status "lockout" (see :meth:`LoginInfo.locked_out` for whether it is over)."""
        return [a for a in self.accounts if a.status == "lockout"]

    def failing(self) -> list[LoginInfo]:
        """Failed logins recorded on accounts that are not locked (yet)."""
        return [a for a in self.accounts if a.failures and a.status != "lockout"]

    def expired(self, now: datetime) -> list[LoginInfo]:
        return sorted(
            (
                a
                for a in self.accounts
                if a.status == "active" and a.password_expires and a.password_expires <= now
            ),
            key=lambda a: a.password_expires or now,
        )

    def expiring(self, now: datetime, days: int) -> list[LoginInfo]:
        limit = now + timedelta(days=days)
        return sorted(
            (
                a
                for a in self.accounts
                if a.status == "active" and a.password_expires and now < a.password_expires <= limit
            ),
            key=lambda a: a.password_expires or now,
        )

    def never(self, now: datetime, days: int) -> list[LoginInfo]:
        """Active, never logged in, created at least ``days`` ago."""
        return [
            a
            for a in self.accounts
            if a.status == "active"
            and a.last_logon is None
            and a.created is not None
            and _days(now - a.created) >= days
        ]

    def inactive(self, now: datetime, days: int) -> list[LoginInfo]:
        """Active, last login at least ``days`` ago (oldest first)."""
        return sorted(
            (
                a
                for a in self.accounts
                if a.status == "active"
                and a.last_logon is not None
                and _days(now - a.last_logon) >= days
            ),
            key=lambda a: a.last_logon or now,
        )


def collect(
    client: SoapClient,
    *,
    domain: str | None = None,
    query: str | None = None,
    progress: Callable[[int], None] | None = None,
) -> LoginReport:
    """Login information of every account (with the values from the class of service)."""
    report = LoginReport()
    for acc in search_accounts(
        client, domain=domain, query=query, attrs=LOGIN_ATTRS, apply_cos=True
    ):
        report.accounts.append(LoginInfo.from_attrs(acc.name, acc.id, acc.attrs))
        if progress is not None:
            progress(len(report.accounts))
    report.accounts.sort(key=lambda a: a.name.lower())
    return report


def collect_locked(client: SoapClient, *, domain: str | None = None) -> list[LoginInfo]:
    """Only the accounts the server has locked out after failed logins."""
    report = collect(client, domain=domain, query="(zimbraAccountStatus=lockout)")
    return report.locked()  # filtered again: the query is only a hint for the server


def login_info(client: SoapClient, name: str) -> LoginInfo:
    """One account, values inherited from the class of service included (applyCos 1)."""
    resp = client.call(
        "GetAccountRequest",
        NS_ADMIN,
        {
            "applyCos": 1,
            "attrs": ",".join(LOGIN_ATTRS),
            "account": {"by": "name", "_content": name},
        },
    )
    node = next((x for x in as_list(resp.get("account")) if isinstance(x, dict)), {})
    return LoginInfo.from_attrs(
        str(node.get("name", name)), str(node.get("id", "")), attrs_dict(node)
    )


# --------------------------------------------------------------------------- sessions
@dataclass(frozen=True)
class Session:
    kind: str  # soap | imap | admin
    account: str
    account_id: str
    session_id: str
    created: datetime | None
    accessed: datetime | None


def _ms(value: Any) -> datetime | None:
    n = as_int(value)
    if n <= 0:
        return None
    try:
        return datetime.fromtimestamp(n / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def get_sessions(client: SoapClient, kind: str) -> list[Session]:
    """Sessions of one type on the server that answers, most recently used first."""
    if kind not in SESSION_TYPES:
        raise ValueError(tr("Unknown session type: {kind}", kind=kind))
    out: list[Session] = []
    offset = 0
    while True:
        req: dict[str, Any] = {
            "type": kind,
            "sortBy": "accessedDesc",
            "offset": offset,
            "limit": SESSION_PAGE,
        }
        if offset == 0:
            req["refresh"] = 1
        resp = client.call("GetSessionsRequest", NS_ADMIN, req)
        items = [s for s in as_list(resp.get("s")) if isinstance(s, dict)]
        for s in items:
            out.append(
                Session(
                    kind=kind,
                    account=str(s.get("name", "")),
                    account_id=str(s.get("zid", "")),
                    session_id=str(s.get("sid", "")),
                    created=_ms(s.get("cd")),
                    accessed=_ms(s.get("ld")),
                )
            )
        if not as_bool(resp.get("more")) or not items:
            return out
        offset += len(items)


@dataclass
class Sessions:
    sessions: list[Session] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)  # type -> message

    def of(self, account: str) -> list[Session]:
        return [s for s in self.sessions if s.account.lower() == account.lower()]

    def by_account(self) -> dict[str, list[Session]]:
        out: dict[str, list[Session]] = {}
        for s in self.sessions:
            out.setdefault(s.account, []).append(s)
        return dict(sorted(out.items(), key=lambda kv: kv[0].lower()))


def all_sessions(client: SoapClient, kinds: Iterable[str] = SESSION_TYPES) -> Sessions:
    """Every type; a type the server refuses is reported, the others still shown."""
    result = Sessions()
    for kind in kinds:
        try:
            result.sessions += get_sessions(client, kind)
        except DiamanteError as exc:
            result.errors[kind] = str(redact(str(exc)))
    return result
