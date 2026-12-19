"""End the web sessions of a user (write action: delegated access, confirmed, audited).

There is no admin request to end another user's session. Diamante opens a delegated
session as the user (``DelegateAuthRequest``) and sends ``EndSessionRequest`` with
``all=1`` ("clear all web sessions of the user") in urn:zimbraAccount. The request
"has no effect if called in a <nosession> context" and Diamante's SOAP context carries
no session element: whether it works this way, and whether it also ends IMAP
sessions, is not yet verified on a real server (open point 27).
"""

from __future__ import annotations

from diamante.core.auth import NS_ACCOUNT
from diamante.core.i18n import t
from diamante.core.soap import DelegatedClient, SoapClient
from diamante.core.writes import PlannedChange
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.logins.api import Session

END_SESSIONS_NOTES = ("lgp.note.delegated", "lgp.note.imap")  # i18n keys


def _end_all(client: SoapClient, account: str) -> None:
    with DelegatedClient(client, account) as session:
        session.call("EndSessionRequest", NS_ACCOUNT, {"all": 1}, idempotent=False)


def _kind(kind: str) -> str:
    shown = t(f"logins.session.{kind}")
    return kind if shown.startswith("logins.session.") else shown


def plan_end_sessions(account: str, sessions: list[Session] | None = None) -> Plan:
    plan = Plan(title=t("lgp.title", name=account), account=account)
    lines = tuple(
        f"{_kind(s.kind)} {s.session_id or '?'}"
        + (
            t("lgp.last_used", when=f"{s.accessed.astimezone():%Y-%m-%d %H:%M}")
            if s.accessed
            else ""
        )
        for s in (sessions or [])
    )
    plan.steps.append(
        Step(
            change=PlannedChange(
                action="account.sessions.end",
                target=account,
                summary=t("lgp.end", name=account),
                lines=lines or (t("lgp.all"),),
                details={"delegated": True, "sessions": len(sessions or [])},
            ),
            run=lambda c: _end_all(c, account),
            rollback=t("lgp.undo"),
        )
    )
    plan.notes += [t(key) for key in END_SESSIONS_NOTES]
    return plan
