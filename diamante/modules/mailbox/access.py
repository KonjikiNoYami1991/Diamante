"""Opening a mailbox: the user's own (user profile) or another one through delegated
access (admin profile: write mode, confirmation by the caller, one audit entry per open).
Exports are recorded in the audit log too: they copy personal data out of the server.
"""

from __future__ import annotations

from pathlib import Path

from diamante.core.audit import AuditEntry, AuditLog
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile
from diamante.core.soap import DelegatedClient, SoapClient
from diamante.core.writes import PlannedChange, execute, require_write_mode
from diamante.modules.accounts.api import validate_email


def needs_delegation(client: SoapClient) -> bool:
    return client.is_admin


def access_change(account: str, purpose: str) -> PlannedChange:
    """What the user confirms (and the audit log records) before a delegated open."""
    return PlannedChange(
        action="mailbox.delegate",
        target=account,
        summary=t("mbp.delegate", name=account, purpose=purpose),
        details={"purpose": purpose},
    )


def open_mailbox(
    client: SoapClient,
    profile: Profile,
    account: str | None,
    *,
    purpose: str,
    audit: AuditLog | None = None,
) -> SoapClient:
    """A session acting as the mailbox owner.

    User profile: the client itself (only its own mailbox). Admin profile: a new
    :class:`DelegatedClient`, opened through the write gate (audited). The caller closes it.
    """
    if not needs_delegation(client):
        if account and account.strip().lower() != profile.username.strip().lower():
            raise ValueError(tr("A user profile can open only its own mailbox."))
        return client
    if not account:
        raise ValueError(tr("Give the account whose mailbox to open."))
    account = validate_email(account, "account")
    require_write_mode(profile)
    session = DelegatedClient(client, account)
    execute(profile, access_change(account, purpose), session.login, dry_run=False, audit=audit)
    return session


def record_export(
    profile: Profile,
    account: str,
    folder: Path,
    message_ids: list[str],
    result: str,
    *,
    audit: AuditLog | None = None,
) -> None:
    (audit or AuditLog()).record(
        AuditEntry(
            action="mailbox.export",
            target=account,
            result=result,
            profile=profile.name,
            dry_run=False,
            details={
                "server": profile.host,
                "login": profile.username,
                "folder": str(folder),
                "messages": len(message_ids),
                "ids": message_ids[:1000],
            },
        )
    )
