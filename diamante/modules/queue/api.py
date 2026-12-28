"""MTA mail queue calls (urn:zimbraAdmin): GetMailQueue, MailQueueAction, MailQueueFlush.

Shapes from the Carbonio SOAP API reference (v4.36.3). Points the reference leaves open,
chosen with the maintainer and to verify on a real server (ROADMAP open points):

* ``MailQueueAction by="id"``: the IDs are sent as the comma separated text of
  ``action`` (``_content``). ``ALL`` is never sent: only explicit IDs.
* Query field names: the ``qs`` summary types / ``qi`` attributes (``FILTER_FIELDS``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_bool, as_int, as_list

QUEUES = ("deferred", "active", "hold", "incoming", "corrupt")
FILTER_FIELDS = ("from", "to", "fromdomain", "todomain", "reason", "host", "addr")
OPERATIONS = ("hold", "release", "requeue", "delete")
DEFAULT_LIMIT = 50
MAX_IDS_PER_ACTION = 500
# Postfix queue IDs: short (hex) or long (base-52 + "z"/"x" separators) form.
_QUEUE_ID = re.compile(r"^[A-Za-z0-9]{6,32}$")
_QUEUE_NAME = re.compile(r"^[a-z]{1,32}$")


@dataclass(frozen=True)
class QueueItem:
    id: str
    time: datetime | None
    sender: str
    recipients: str
    fromdomain: str
    todomain: str
    size: int
    host: str
    addr: str
    reason: str
    filter: str
    received: str


@dataclass(frozen=True)
class SummaryItem:
    text: str
    count: int


@dataclass
class QueuePage:
    server: str
    queue: str
    scan_time: datetime | None
    scanning: bool  # scan still in progress: ask again later
    total: int
    more: bool
    offset: int
    summaries: dict[str, list[SummaryItem]] = field(default_factory=dict)
    items: list[QueueItem] = field(default_factory=list)


def parse_epoch(value: Any) -> datetime | None:
    """Queue times are epoch numbers (seconds or milliseconds); anything else -> None."""
    n = as_int(value, -1)
    if n <= 0:
        return None
    if n > 10**11:  # milliseconds
        n //= 1000
    try:
        return datetime.fromtimestamp(n, UTC)
    except (OverflowError, OSError, ValueError):
        return None


def validate_queue_name(queue: str) -> str:
    if not _QUEUE_NAME.match(queue):
        raise ValueError(tr("Invalid queue name: {queue!r}", queue=queue))
    return queue


def validate_ids(ids: list[str]) -> list[str]:
    """Explicit, well-formed, de-duplicated IDs only (never ``ALL``)."""
    clean = list(dict.fromkeys(i.strip() for i in ids if i.strip()))
    if not clean:
        raise ValueError(tr("No queue IDs given."))
    if len(clean) > MAX_IDS_PER_ACTION:
        raise ValueError(
            tr(
                "Too many IDs in one action (max {max_ids_per_action}).",
                max_ids_per_action=MAX_IDS_PER_ACTION,
            )
        )
    bad = [i for i in clean if not _QUEUE_ID.match(i) or i.upper() == "ALL"]
    if bad:
        raise ValueError(tr("Invalid queue IDs: {bad}", bad=", ".join(bad[:5])))
    return clean


def _query(offset: int, limit: int, filters: dict[str, list[str]] | None) -> dict[str, Any]:
    query: dict[str, Any] = {"offset": offset, "limit": limit}
    fields = []
    for name, values in (filters or {}).items():
        if name not in FILTER_FIELDS:
            raise ValueError(tr("Unknown filter field: {name}", name=name))
        values = [v for v in values if v]
        if values:
            fields.append({"name": name, "match": [{"value": v} for v in values]})
    if fields:
        query["field"] = fields
    return query


def _item(qi: dict[str, Any]) -> QueueItem:
    def s(key: str) -> str:
        return str(qi.get(key) or "")

    return QueueItem(
        id=s("id"),
        time=parse_epoch(qi.get("time")),
        sender=s("from"),
        recipients=s("to"),
        fromdomain=s("fromdomain"),
        todomain=s("todomain"),
        size=as_int(qi.get("size")),
        host=s("host"),
        addr=s("addr"),
        reason=s("reason"),
        filter=s("filter"),
        received=s("received"),
    )


def get_queue(
    client: SoapClient,
    server: str,
    queue: str,
    *,
    offset: int = 0,
    limit: int = DEFAULT_LIMIT,
    filters: dict[str, list[str]] | None = None,
    scan: bool = False,
    wait_s: int | None = None,
) -> QueuePage:
    """One page of a queue plus its summaries. ``scan`` forces a new queue scan."""
    queue_req: dict[str, Any] = {
        "name": validate_queue_name(queue),
        "query": _query(offset, limit, filters),
    }
    if scan:
        queue_req["scan"] = 1
    if wait_s is not None:
        queue_req["wait"] = wait_s
    resp = client.call(
        "GetMailQueueRequest", NS_ADMIN, {"server": {"name": server, "queue": queue_req}}
    )
    srv = next((x for x in as_list(resp.get("server")) if isinstance(x, dict)), {})
    q = next((x for x in as_list(srv.get("queue")) if isinstance(x, dict)), {})
    summaries: dict[str, list[SummaryItem]] = {}
    for qs in as_list(q.get("qs")):
        if isinstance(qs, dict) and qs.get("type"):
            summaries[str(qs["type"])] = sorted(
                (
                    SummaryItem(str(i.get("t", "")), as_int(i.get("n")))
                    for i in as_list(qs.get("qsi"))
                    if isinstance(i, dict)
                ),
                key=lambda i: (-i.count, i.text),
            )
    return QueuePage(
        server=str(srv.get("name") or server),
        queue=str(q.get("name") or queue),
        scan_time=parse_epoch(q.get("time")),
        scanning=as_bool(q.get("scan")),
        total=as_int(q.get("total")),
        more=as_bool(q.get("more")),
        offset=offset,
        summaries=summaries,
        items=[_item(qi) for qi in as_list(q.get("qi")) if isinstance(qi, dict)],
    )


# --------------------------------------------------------------------------- writes
# Never call these directly from a UI: go through diamante.core.writes.execute(), which
# enforces write mode, dry run and the audit log.
def action_body(server: str, queue: str, op: str, ids: list[str]) -> dict[str, Any]:
    if op not in OPERATIONS:
        raise ValueError(tr("Unknown queue operation: {op}", op=op))
    return {
        "server": {
            "name": server,
            "queue": {
                "name": validate_queue_name(queue),
                "action": {"op": op, "by": "id", "_content": ",".join(validate_ids(ids))},
            },
        }
    }


def queue_action(client: SoapClient, server: str, queue: str, op: str, ids: list[str]) -> None:
    client.call(
        "MailQueueActionRequest", NS_ADMIN, action_body(server, queue, op, ids), idempotent=False
    )


def flush(client: SoapClient, server: str) -> None:
    """``postqueue -f`` on one MTA: retries delivery of every deferred message."""
    client.call("MailQueueFlushRequest", NS_ADMIN, {"server": {"name": server}}, idempotent=False)
