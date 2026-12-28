"""Building a watcher from user input (shared by the CLI and the GUI)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile
from diamante.core.soap import SoapClient
from diamante.modules.mailbox import access
from diamante.modules.mailbox import api as mailbox
from diamante.modules.watcher.checkpoint import CheckpointStore, watch_key
from diamante.modules.watcher.engine import EventFn, Watcher
from diamante.modules.watcher.rules import RuleContext, build_rules


@dataclass(frozen=True)
class WatchSpec:
    account: str | None  # None: the user profile's own mailbox
    folder: str  # folder path, e.g. /Inbox
    rules: tuple[str, ...]
    output: Path
    backlog: int = 0

    def purpose(self) -> str:
        return t(
            "mbp.purpose.watch", folder=self.folder, rules=", ".join(self.rules), output=self.output
        )


def resolve_folder(session: SoapClient, path: str) -> mailbox.Folder:
    wanted = "/" + path.strip().strip("/")
    for folder in mailbox.get_folders(session):
        if folder.path.lower() == wanted.lower():
            return folder
    raise ValueError(tr("Folder not found: {path}", path=path))


def store_for(profile: Profile, account: str, folder: str) -> CheckpointStore:
    return CheckpointStore(watch_key(profile.id, account, folder), account, folder)


def build_watcher(
    client: SoapClient, profile: Profile, spec: WatchSpec, *, on_event: EventFn | None = None
) -> Watcher:
    """Open the mailbox (delegated access is audited) and resolve folder and rules."""
    rules = build_rules(list(spec.rules))  # validated before any mailbox access
    session = access.open_mailbox(client, profile, spec.account, purpose=spec.purpose())
    account = spec.account or profile.username
    folder = resolve_folder(session, spec.folder)
    spec.output.mkdir(parents=True, exist_ok=True)
    return Watcher(
        session,
        folder,
        rules,
        RuleContext(account, folder.path, spec.output.resolve()),
        store_for(profile, account, folder.path),
        on_event=on_event,
        backlog=spec.backlog,
    )
