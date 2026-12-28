"""Queue write actions as planned changes (confirmation + dry run + audit via core.writes)."""

from __future__ import annotations

from diamante.core.audit import AuditLog
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile
from diamante.core.soap import SoapClient
from diamante.core.writes import PlannedChange, execute
from diamante.modules.queue import api


def plan_action(
    server: str,
    queue: str,
    op: str,
    ids: list[str],
    items: dict[str, api.QueueItem] | None = None,
) -> PlannedChange:
    """``items`` (id -> item, from the viewer) adds sender/recipients to each line."""
    clean = api.validate_ids(ids)
    api.validate_queue_name(queue)
    if op not in api.OPERATIONS:
        raise ValueError(tr("Unknown queue operation: {op}", op=op))
    lines = []
    for qid in clean:
        item = (items or {}).get(qid)
        lines.append(f"{qid}  {item.sender} → {item.recipients}" if item else qid)
    return PlannedChange(
        action=f"queue.{op}",
        target=f"{server}/{queue}",
        summary=t(
            "qp.action",
            op=t(f"queue.op.{op}"),
            n=len(clean),
            queue=t("queue.name", label=t(f"queue.kind.{queue}"), name=queue),
            server=server,
        ),
        lines=tuple(lines),
        details={"server_mta": server, "queue": queue, "op": op, "ids": clean},
    )


def plan_flush(server: str) -> PlannedChange:
    return PlannedChange(
        action="queue.flush",
        target=server,
        summary=t("qp.flush", server=server),
        details={"server_mta": server},
    )


def run_action(
    client: SoapClient | None,
    profile: Profile,
    change: PlannedChange,
    *,
    dry_run: bool,
    audit: AuditLog | None = None,
) -> str:
    """``client`` may be None for a dry run (nothing is sent)."""
    d = change.details
    if change.action == "queue.flush":
        return execute(
            profile,
            change,
            lambda: api.flush(client, d["server_mta"]),
            dry_run=dry_run,
            audit=audit,
        )
    return execute(
        profile,
        change,
        lambda: api.queue_action(client, d["server_mta"], d["queue"], d["op"], d["ids"]),
        dry_run=dry_run,
        audit=audit,
    )
