"""Mailbox maintenance of an account (urn:zimbraAdmin, API reference 4.36.3; all
"proxied to the account's home server").

- ``GetMailbox``: the mailbox id and its size in bytes (``s``).
- ``RecalculateMailboxCounts``: "forces immediate recalculation of total mailbox quota
  usage and all folder unread and size counts"; answers the space used.
- ``ReIndex`` with ``action`` start / status / cancel: rebuild the search index of the
  whole mailbox (``types`` and ``ids`` are not sent); answers a ``status`` word and,
  while running, the progress (succeeded, failed, remaining).

Reading is free; recalculating and re-indexing change the server's work and go through
the usual plan (confirmation, dry run, audit). Not yet verified on a real server."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from diamante.core.auth import NS_ADMIN
from diamante.core.i18n import t, tr
from diamante.core.soap import SoapClient
from diamante.core.values import as_int, as_list, human_size
from diamante.core.writes import PlannedChange
from diamante.modules.accounts.api import Account
from diamante.modules.accounts.plans import Plan, Step

ACTIONS = ("start", "status", "cancel")


def _node(resp: dict[str, Any], key: str) -> dict[str, Any]:
    return next((n for n in as_list(resp.get(key)) if isinstance(n, dict)), {})


def mailbox_size(client: SoapClient, account_id: str) -> tuple[int, int]:
    """(mailbox id, size in bytes)."""
    resp = client.call("GetMailboxRequest", NS_ADMIN, {"mbox": {"id": account_id}})
    node = _node(resp, "mbox")
    return as_int(node.get("mbxid"), 0), as_int(node.get("s"), 0)


def recalculate(client: SoapClient, account_id: str) -> int:
    """Space used after the recalculation, in bytes."""
    resp = client.call(
        "RecalculateMailboxCountsRequest",
        NS_ADMIN,
        {"mbox": {"id": account_id}},
        idempotent=False,
    )
    return as_int(_node(resp, "mbox").get("used"), 0)


@dataclass(frozen=True)
class IndexState:
    status: str  # the server's word: started, running, idle, cancelled…
    succeeded: int = 0
    failed: int = 0
    remaining: int = 0
    progress: bool = False

    def words(self) -> str:
        key = f"maint.index.{self.status}"
        shown = t(key) if t(key) != key else t("maint.index.other", status=self.status)
        if self.progress:
            shown += " · " + t(
                "maint.index.progress",
                done=self.succeeded,
                failed=self.failed,
                remaining=self.remaining,
            )
        return shown


def reindex(client: SoapClient, account_id: str, action: str) -> IndexState:
    if action not in ACTIONS:
        raise ValueError(tr("Unknown re-index action: {action}", action=action))
    resp = client.call(
        "ReIndexRequest",
        NS_ADMIN,
        {"action": action, "mbox": {"id": account_id}},
        idempotent=action == "status",
    )
    progress = _node(resp, "progress")
    return IndexState(
        str(resp.get("status", "")),
        as_int(progress.get("numSucceeded"), 0),
        as_int(progress.get("numFailed"), 0),
        as_int(progress.get("numRemaining"), 0),
        bool(progress),
    )


def size_words(size: int) -> str:
    return t("maint.size", size=human_size(size))


def _plan(account: Account, action: str, key: str, run: Any) -> Plan:
    plan = Plan(title=t(f"{key}.title", name=account.name), account=account.name)
    plan.steps.append(
        Step(
            change=PlannedChange(
                action=action,
                target=account.name,
                summary=t(key, name=account.name),
                lines=(t(f"{key}.line"),),
                details={"account_id": account.id},
            ),
            run=run,
            rollback=t(f"{key}.undo"),
        )
    )
    return plan


def plan_recalculate(account: Account) -> Plan:
    return _plan(
        account, "mailbox.recalculate", "maintp.recalc", lambda c: recalculate(c, account.id)
    )


def plan_reindex(account: Account) -> Plan:
    return _plan(
        account, "mailbox.reindex", "maintp.reindex", lambda c: reindex(c, account.id, "start")
    )


def plan_cancel_reindex(account: Account) -> Plan:
    return _plan(
        account,
        "mailbox.reindex_cancel",
        "maintp.cancel",
        lambda c: reindex(c, account.id, "cancel"),
    )
