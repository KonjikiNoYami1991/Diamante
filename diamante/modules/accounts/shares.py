"""Who may open a mailbox's folders (shared mailboxes such as office@): folder shares
read with the admin ``GetShareInfo`` and changed as plans.

A change is made inside the mailbox, through delegated access (``DelegateAuth``) to it,
with ``FolderAction`` ``op="grant"`` (``grant@perm``, ``gt``, ``d``) or ``op="!grant"``
(``zid``), as the bulk alignment already does; the step's summary says so and the audit
log records it. The folder is found with ``GetFolder`` (``folder@path``); the whole
mailbox is the root folder, id 1 ("if none is present, the descent of the folder
hierarchy begins at the mailbox's root folder (id 1)"). Rights letters as documented on
``GetFolder`` (reference 4.36.3): (r)ead, (w)rite, (i)nsert, (d)elete, (a)dminister,
workflow action (x). Whether subfolders follow a grant on their parent is not documented
(open point 23); a different right for a grantee who already has one is revoked and
given again (open point 20).
"""

from __future__ import annotations

from diamante.core.i18n import t
from diamante.core.soap import DelegatedClient, SoapClient
from diamante.core.writes import PlannedChange
from diamante.modules.accounts import api
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.audit_reports.api import Share
from diamante.modules.bulk import api as folders

ROOT = "/"
ROOT_ID = "1"
LEVELS = {"read": "r", "edit": "rwidx", "manage": "rwidxa"}
GRANTEE_TYPES = ("usr", "grp")


def normalize_folder(folder: str) -> str:
    """'/Inbox', 'Inbox' -> '/Inbox'; '' and '/' -> '/' (the whole mailbox)."""
    folder = folder.strip().rstrip("/")
    if not folder:
        return ROOT
    return folder if folder.startswith("/") else "/" + folder


def _same_folder(share: Share, folder: str) -> bool:
    if folder == ROOT:
        return share.folder_id == ROOT_ID or normalize_folder(share.folder_path) == ROOT
    return normalize_folder(share.folder_path).lower() == folder.lower()


def level_of(rights: str) -> str:
    """The level whose letters are exactly ``rights`` (any order), or ''."""
    for level, letters in LEVELS.items():
        if sorted(rights) == sorted(letters):
            return level
    return ""


def _folder_id(session: SoapClient, folder: str) -> str:
    return ROOT_ID if folder == ROOT else folders.folder_by_path(session, folder)[0]


def _grant(
    c: SoapClient, owner: str, folder: str, gt: str, grantee: str, perm: str, old: Share | None
) -> None:
    with DelegatedClient(c, owner) as session:
        folder_id = _folder_id(session, folder)
        if old is not None:
            folders.revoke_folder(session, old.folder_id or folder_id, old.grantee_id)
        folders.grant_folder(session, folder_id, gt, grantee, perm)


def _revoke(c: SoapClient, owner: str, share: Share) -> None:
    with DelegatedClient(c, owner) as session:
        folders.revoke_folder(session, share.folder_id, share.grantee_id)


def _where(folder: str) -> str:
    return t("shp.whole") if folder == ROOT else folder


def rights_text(rights: str) -> str:
    """Folder rights in words: the level when the letters match one, else the letters."""
    level = level_of(rights)
    return t(f"account.access.level.{level}") if level else t("shp.letters", rights=rights)


def plan_shares(
    account: api.Account,
    current: list[Share],
    *,
    folder: str = "",
    grantee: str = "",
    grantee_type: str = "usr",
    level: str = "",
    revoke: tuple[Share, ...] = (),
) -> Plan:
    """Share ``folder`` with ``grantee`` at ``level`` and/or remove the given shares,
    compared with the shares on the server (``current``, read just before)."""
    owner = account.name
    plan = Plan(title=t("shp.title", name=owner), account=owner)
    delegated = t("shp.delegated", name=owner)
    if grantee:
        who = api.validate_email(grantee, "grantee")
        if who.lower() in account.addresses:
            raise ValueError(t("shp.err.itself"))
        if grantee_type not in GRANTEE_TYPES:
            raise ValueError(t("shp.err.type", types=", ".join(GRANTEE_TYPES)))
        if level not in LEVELS:
            raise ValueError(t("shp.err.level", levels=", ".join(LEVELS)))
        where = normalize_folder(folder)
        perm = LEVELS[level]
        old = next(
            (
                s
                for s in current
                if _same_folder(s, where) and s.grantee_name.lower() == who.lower()
            ),
            None,
        )
        if old is not None and sorted(old.rights) == sorted(perm):
            plan.notes.append(
                t("shp.already", who=who, level=rights_text(perm), where=_where(where))
            )
        elif old is not None and not old.grantee_id:
            plan.notes.append(
                t("shp.no_id", who=who, level=rights_text(old.rights), where=_where(where))
            )
        else:
            kind = t(f"account.access.gt.{grantee_type}")
            lines = [
                t(
                    "shp.line.grant",
                    where=_where(where),
                    kind=kind,
                    who=who,
                    level=rights_text(perm),
                )
            ]
            if old is not None:
                lines.insert(
                    0,
                    t(
                        "shp.line.revoke",
                        where=_where(where),
                        who=who,
                        level=rights_text(old.rights),
                    ),
                )
            plan.steps.append(
                Step(
                    PlannedChange(
                        "account.share.grant",
                        owner,
                        t(
                            "shp.change" if old else "shp.give",
                            level=rights_text(perm),
                            where=_where(where),
                            who=who,
                        )
                        + f" {delegated}",
                        tuple(lines),
                        {
                            "folder": where,
                            "grantee": who,
                            "grantee_type": grantee_type,
                            "rights": perm,
                            "previous": old.rights if old else "",
                        },
                    ),
                    run=lambda c: _grant(c, owner, where, grantee_type, who, perm, old),
                    rollback=(
                        t("shp.back", level=rights_text(old.rights), who=who)
                        if old
                        else t("shp.remove", who=who, where=_where(where))
                    ),
                )
            )
    for share in revoke:
        name = share.grantee_name or share.grantee_type
        where = normalize_folder(share.folder_path)
        if share not in current:
            plan.notes.append(t("shp.gone", who=name, where=_where(where)))
            continue
        if not share.grantee_id or not share.folder_id:
            plan.notes.append(t("shp.unknown", who=name, where=_where(where)))
            continue
        plan.steps.append(
            Step(
                PlannedChange(
                    "account.share.revoke",
                    owner,
                    t("shp.remove", who=name, where=_where(where)) + f" {delegated}",
                    (
                        t(
                            "shp.line.revoke",
                            where=_where(where),
                            who=name,
                            level=rights_text(share.rights),
                        ),
                    ),
                    {"folder": where, "grantee": name, "previous": share.rights},
                ),
                run=lambda c, s=share: _revoke(c, owner, s),
                rollback=t(
                    "shp.again", level=rights_text(share.rights), where=_where(where), who=name
                ),
            )
        )
    if not plan.steps and not plan.notes:
        plan.notes.append(t("plan.nothing"))
    return plan
