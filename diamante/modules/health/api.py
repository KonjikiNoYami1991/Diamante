"""Read-only admin SOAP calls used by the health module.

Every request and attribute below is taken from the Carbonio SOAP API reference
(urn:zimbraAdmin, v4.36.3): CheckHealth, GetServiceStatus, GetAllServers,
GetMailQueueInfo, GetAllDomains, GetQuotaUsage, GetServerStats.

Assumption to verify on a real server (documented only as "0 | 1"): the text of a
GetServiceStatus ``status`` element is 1 when the service is running.
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from diamante.core.auth import NS_ADMIN, scalar
from diamante.core.errors import DiamanteError
from diamante.core.redact import redact
from diamante.core.scope import scope_of
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_int, as_list

QUOTA_PAGE_SIZE = 100
MAX_PARALLEL = 8


@dataclass(frozen=True)
class ServiceStatus:
    server: str
    service: str
    running: bool
    t: int  # seconds since the epoch (UTC)


@dataclass(frozen=True)
class QueueInfo:
    server: str
    queues: dict[str, int]
    error: str | None = None

    @property
    def total(self) -> int:
        return sum(self.queues.values())


@dataclass(frozen=True)
class QuotaEntry:
    name: str
    used: int  # bytes
    limit: int  # bytes, 0 = unlimited

    @property
    def percent(self) -> float:
        return 100.0 * self.used / self.limit if self.limit > 0 else 0.0


@dataclass(frozen=True)
class QuotaPage:
    accounts: list[QuotaEntry]
    more: bool
    total: int


def check_health(client: SoapClient) -> bool:
    return as_bool(client.call("CheckHealthRequest", NS_ADMIN).get("healthy"))


def service_status(client: SoapClient) -> list[ServiceStatus]:
    resp = client.call("GetServiceStatusRequest", NS_ADMIN)
    return [
        ServiceStatus(
            server=str(item.get("server", "")),
            service=str(item.get("service", "")),
            running=as_bool(item.get("_content")),
            t=as_int(item.get("t")),
        )
        for item in as_list(resp.get("status"))
        if isinstance(item, dict)
    ]


def server_names(client: SoapClient, service: str | None = None) -> list[str]:
    attrs = {"service": service} if service else {}
    resp = client.call("GetAllServersRequest", NS_ADMIN, attrs)
    return sorted(
        str(s["name"]) for s in as_list(resp.get("server")) if isinstance(s, dict) and s.get("name")
    )


def mail_queue_info(client: SoapClient, server: str) -> QueueInfo:
    resp = client.call("GetMailQueueInfoRequest", NS_ADMIN, {"server": {"name": server}})
    node = next((s for s in as_list(resp.get("server")) if isinstance(s, dict)), {})
    queues = {
        str(q.get("name")): as_int(q.get("n"))
        for q in as_list(node.get("queue"))
        if isinstance(q, dict) and q.get("name")
    }
    return QueueInfo(server=str(node.get("name") or server), queues=queues)


def mail_queues_parallel(client: SoapClient, servers: list[str]) -> list[QueueInfo]:
    """Query every MTA in parallel (the docs advise it: each call waits for the count)."""

    def one(server: str) -> QueueInfo:
        worker = client.fork()
        try:
            return mail_queue_info(worker, server)
        except DiamanteError as exc:
            return QueueInfo(server=server, queues={}, error=str(redact(str(exc))))
        finally:
            worker.close()

    if not servers:
        return []
    client.fork().close()  # make sure we are logged in before spawning workers
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(servers))) as pool:
        return list(pool.map(one, servers))


def domain_names(client: SoapClient, *, scoped: bool = True) -> list[str]:
    """The domains, limited to a delegated admin's own (:mod:`diamante.core.scope`);
    ``scoped=False`` for every domain the server returns (e.g. to tell an internal
    address from an external one)."""
    resp = client.call("GetAllDomainsRequest", NS_ADMIN)
    names = sorted(
        str(d["name"]) for d in as_list(resp.get("domain")) if isinstance(d, dict) and d.get("name")
    )
    return scope_of(getattr(client, "profile", None)).keep(names) if scoped else names


def quota_usage(
    client: SoapClient,
    domain: str,
    *,
    limit: int = QUOTA_PAGE_SIZE,
    offset: int = 0,
    sort_by: str = "percentUsed",
) -> QuotaPage:
    """One page of GetQuotaUsage for a domain, across all mailbox servers.

    ``allServers`` with ``domain`` avoids the ``targetServer`` header, whose JSON form
    is not documented.
    """
    resp = client.call(
        "GetQuotaUsageRequest",
        NS_ADMIN,
        {
            "domain": domain,
            "allServers": 1,
            "limit": limit,
            "offset": offset,
            "sortBy": sort_by,
            "sortAscending": 0,
        },
    )
    accounts = [
        QuotaEntry(
            name=str(a.get("name", "")), used=as_int(a.get("used")), limit=as_int(a.get("limit"))
        )
        for a in as_list(resp.get("account"))
        if isinstance(a, dict)
    ]
    return QuotaPage(
        accounts=accounts, more=as_bool(resp.get("more")), total=as_int(resp.get("searchTotal"))
    )


@dataclass(frozen=True)
class QuotaScan:
    above: list[QuotaEntry]  # accounts at or above the threshold
    fullest: QuotaEntry | None  # highest percentage seen (finite quota), even if below
    total: int = 0  # accounts in the domain (searchTotal of the first page)


def quota_scan(client: SoapClient, domain: str, min_percent: float) -> QuotaScan:
    """Accounts of ``domain`` using at least ``min_percent`` of a finite quota.

    Pages are sorted by percentUsed descending, so paging stops at the first page
    whose last account is below the threshold.
    """
    above: list[QuotaEntry] = []
    fullest: QuotaEntry | None = None
    total = 0
    offset = 0
    while True:
        page = quota_usage(client, domain, offset=offset)
        total = total or page.total
        for entry in page.accounts:
            if entry.limit <= 0:
                continue
            if fullest is None or entry.percent > fullest.percent:
                fullest = entry
            if entry.percent >= min_percent:
                above.append(entry)
        if not page.more or not page.accounts:
            break
        if page.accounts[-1].percent < min_percent:  # unlimited accounts count as 0 %
            break
        offset += len(page.accounts)
    return QuotaScan(above=above, fullest=fullest, total=total)


def quota_above(client: SoapClient, domain: str, min_percent: float) -> Iterator[QuotaEntry]:
    yield from quota_scan(client, domain, min_percent).above


def server_stats(client: SoapClient) -> list[tuple[str, str, str]]:
    resp = client.call("GetServerStatsRequest", NS_ADMIN)
    return [
        (str(s.get("name", "")), str(s.get("description", "")), str(scalar(s) or ""))
        for s in as_list(resp.get("stat"))
        if isinstance(s, dict)
    ]
