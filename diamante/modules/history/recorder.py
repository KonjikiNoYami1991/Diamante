"""Read the health measures once and add them to the profile's history.

Requests (already used by the Health module, verified on the Carbonio SOAP API reference,
urn:zimbraAdmin v4.36.3): ``GetServiceStatus``, ``GetAllServers`` (service ``mta``),
``GetMailQueueInfo``, ``GetAllDomains`` and ``GetQuotaUsage`` (every page of every
domain, ``allServers=1``). Only accounts with a finite quota are kept.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from diamante.core.errors import DiamanteError
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.health import api
from diamante.modules.history.store import HistoryStore

PARTS = ("services", "queue", "quota")
QUOTA_PAGE = 500
Progress = Callable[[str], None]


@dataclass
class RecordResult:
    at: datetime
    rows: int = 0
    accounts: int = 0
    servers: int = 0
    pruned: int = 0
    errors: list[str] = field(default_factory=list)


def read_rows(
    client: SoapClient,
    parts: tuple[str, ...] = PARTS,
    *,
    progress: Progress | None = None,
    result: RecordResult | None = None,
) -> list[tuple[str, str, float]]:
    """The rows of one recording; a part that fails is listed in ``result.errors``."""
    step = progress or (lambda _s: None)
    out: list[tuple[str, str, float]] = []
    res = result or RecordResult(datetime.now(UTC))

    def guarded(name: str, fn: Callable[[], None]) -> None:
        try:
            fn()
        except DiamanteError as exc:
            res.errors.append(f"{name}: {redact(str(exc))}")

    def services() -> None:
        step("services")
        statuses = api.service_status(client)
        if statuses:
            out.append(("services_down", "", sum(1 for s in statuses if not s.running)))
            out.append(("services_total", "", len(statuses)))

    def queues() -> None:
        step("queues")
        for info in api.mail_queues_parallel(client, api.server_names(client, "mta")):
            if info.error:
                res.errors.append(
                    tr("queue {server}: {error}", server=info.server, error=info.error)
                )
                continue
            res.servers += 1
            out.append(("queue", info.server, info.total))
            out.extend(("queue", f"{info.server}/{q}", n) for q, n in sorted(info.queues.items()))

    def quota() -> None:
        for domain in api.domain_names(client):
            step(domain)
            offset = 0
            while True:
                page = api.quota_usage(
                    client, domain, limit=QUOTA_PAGE, offset=offset, sort_by="totalUsed"
                )
                for entry in page.accounts:
                    if entry.limit > 0 and entry.name:
                        out.append(("quota_used", entry.name.lower(), entry.used))
                        out.append(("quota_limit", entry.name.lower(), entry.limit))
                        res.accounts += 1
                if not page.more or not page.accounts:
                    break
                offset += len(page.accounts)

    for name, fn in (("services", services), ("queue", queues), ("quota", quota)):
        if name in parts:
            guarded(name, fn)
    return out


def record(
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    parts: tuple[str, ...] = PARTS,
    store: HistoryStore | None = None,
    progress: Progress | None = None,
    client_factory: Callable[[Profile, Callable[[], str]], SoapClient] | None = None,
    now: datetime | None = None,
) -> RecordResult:
    """One recording: read, store, prune by the profile's retention."""
    bad = [p for p in parts if p not in PARTS]
    if bad or not parts:
        raise ValueError(tr("Unknown parts: {bad}", bad=", ".join(bad) or "(none)"))
    if not profile.use_admin:
        raise ValueError(tr("History needs an admin profile."))
    result = RecordResult(now or datetime.now(UTC))
    factory = client_factory or (lambda p, pw: SoapClient(p, pw))
    with factory(profile, password_provider) as client:
        client.login()  # a wrong password fails here, once
        rows = read_rows(client, parts, progress=progress, result=result)
    target = store or HistoryStore(profile)
    if rows:
        result.rows = target.add(rows, at=result.at)
    result.pruned = target.prune(profile.history_days, now=result.at)
    return result
