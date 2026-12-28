"""Granular alignment: make one or more *receivers* like a *source*, row by row.

1. :func:`read_snapshot` reads each object (read-only). Accounts are read with their own
   values only (``applyCos`` 0): what an account inherits from its COS is never copied.
   Secret attributes are left out entirely.
2. :func:`comparison` lines the source and the receivers up (``diamante.modules.compare``)
   so the user can choose what to align: a whole attribute, one value of it, an alias, a
   list membership, a list member, a calendar share, or every difference of a section.
3. :func:`plan_align` turns those choices into a :class:`~diamante.modules.accounts.plans.Plan`
   per receiver (write mode, confirmation, dry run and audit log as for every change).

What "align" means for each section (the receiver ends up like the source):

* ``attrs``: the receiver gets the source's values (none: the attribute is removed); one
  value: added to or removed from the receiver's values. Deny-list in
  :mod:`diamante.modules.bulk.rules`. The COS is matched by name on the receiver's server.
* ``aliases``: an address cannot belong to two accounts, so on the same server an alias is
  *moved* (removed from the source, then added to the receiver; one receiver only).
  On another server it is added. An alias only the receiver has is removed.
* ``memberships``: the receiver is added to / removed from lists (direct memberships only;
  lists are matched by name on the receiver's server).
* ``members`` (lists): members added / removed.
* ``owners`` (lists): shown, not changed (no documented admin request changes owners).
* ``shares`` (calendars): the grant is given on the receiver's folder with the same path,
  through delegated access to the receiver's mailbox; a different right is revoked and
  given again; a share only the receiver has is revoked.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from diamante.core.errors import DiamanteError
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile
from diamante.core.soap import DelegatedClient, SoapClient
from diamante.core.writes import PlannedChange
from diamante.modules.accounts import api as acc_api
from diamante.modules.accounts.plans import (
    Plan,
    Step,
    _dl_remove_step,
    _label,
    change_line,
    restore_note,
)
from diamante.modules.accounts.shares import rights_text
from diamante.modules.audit_reports.api import Share, shares_of
from diamante.modules.bulk import api
from diamante.modules.bulk.rules import deny_reason
from diamante.modules.compare.diff import Comparison, Entity, compare, is_secret_attr
from diamante.modules.compare.sources import (
    GRANTEE_LABEL,
    HIDDEN_BY_KIND,
    SUPPRESSED,
    Options,
    fetch_dl,
)

KINDS = ("account", "cos", "dl", "calendar")
SECTIONS = {
    "account": ("attrs", "aliases", "memberships"),
    "cos": ("attrs",),
    "dl": ("attrs", "members", "owners"),
    "calendar": ("shares",),
}
ALL = "*"
COS_ATTR = "zimbraCOSId"
VIA = "via "


@dataclass(frozen=True)
class Pick:
    """One choice: ``key`` in ``section`` (``*`` = every difference of the section);
    ``value`` (attributes only) = just that value instead of the whole attribute."""

    section: str
    key: str = ALL
    value: str | None = None

    @classmethod
    def parse(cls, text: str) -> Pick:
        """``section[:key[=value]]``, e.g. ``attrs:zimbraFeatureCalendarEnabled``,
        ``attrs:zimbraZimletAvailableZimlets=com_x``, ``memberships``, ``aliases:a@b``."""
        section, _, rest = text.strip().partition(":")
        key, eq, value = rest.partition("=")
        if section not in {s for v in SECTIONS.values() for s in v}:
            raise ValueError(tr("Unknown section: {section}", section=section))
        return cls(section, key.strip() or ALL, value if eq else None)


@dataclass
class Snapshot:
    kind: str
    name: str
    profile: Profile
    id: str = ""
    sections: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    shares: dict[str, Share] = field(default_factory=dict)  # calendar: key -> share
    cos_ids: dict[str, str] = field(default_factory=dict)  # account: COS name -> id

    def entity(self) -> Entity:
        return Entity(self.kind, self.name, self.profile.name, self.sections)


# --------------------------------------------------------------------------- reading
def _share_key(share: Share) -> str:
    grantee = share.grantee_name or GRANTEE_LABEL.get(share.grantee_type, share.grantee_type)
    return f"{share.folder_path} → {grantee}"


def read_snapshot(client: SoapClient, profile: Profile, kind: str, name: str) -> Snapshot:
    """Read one object for alignment (read-only calls)."""
    if kind == "account":
        obj = api.get_account_own(client, name)
        cos = acc_api.all_cos(client)
        by_id = {c.id: c.name for c in cos}
        attrs = {k: v for k, v in obj.attrs.items() if not is_secret_attr(k)}
        if COS_ATTR in attrs:
            attrs[COS_ATTR] = [by_id.get(v, v) for v in attrs[COS_ATTR]]
        aliases = {
            a: [] for a in obj.attrs.get("zimbraMailAlias", []) if a.lower() != obj.name.lower()
        }
        memberships = {
            m.name: ([] if m.direct else [VIA + m.via])
            for m in acc_api.account_membership(client, obj.name)
        }
        return Snapshot(
            kind,
            obj.name,
            profile,
            obj.id,
            {"attrs": attrs, "aliases": aliases, "memberships": memberships},
            cos_ids={c.name: c.id for c in cos},
        )
    if kind == "cos":
        obj = api.get_cos(client, name)
        attrs = {k: v for k, v in obj.attrs.items() if not is_secret_attr(k)}
        return Snapshot(kind, obj.name, profile, obj.id, {"attrs": attrs})
    if kind == "dl":
        entity = fetch_dl(client, name, profile.name, Options(effective=False))
        obj = api.get_dl(client, name)
        sections = dict(entity.sections)
        sections["attrs"] = {
            k: v for k, v in sections["attrs"].items() if not is_secret_attr(k) and k != "dynamic"
        }
        return Snapshot(kind, obj.name, profile, obj.id, sections)
    if kind == "calendar":
        found = {
            _share_key(s): s
            for s in shares_of(client, acc_api.validate_email(name, "account"))
            if s.view == "appointment"
        }
        return Snapshot(
            kind,
            name,
            profile,
            sections={"shares": {k: [s.rights] for k, s in found.items()}},
            shares=found,
        )
    raise ValueError(tr("Unknown object kind: {kind}", kind=kind))


def comparison(
    source: Snapshot, receivers: list[Snapshot], *, show_hidden: bool = False
) -> Comparison:
    hidden_kind = "account" if source.kind == "calendar" else source.kind
    hidden = {} if show_hidden else {"attrs": HIDDEN_BY_KIND[hidden_kind]}
    return compare([source.entity(), *(r.entity() for r in receivers)], hidden=hidden)


# --------------------------------------------------------------------------- planning
def _differing(source: Snapshot, receiver: Snapshot, section: str) -> list[str]:
    a, b = source.sections.get(section, {}), receiver.sections.get(section, {})
    hidden = (
        {h.lower() for h in HIDDEN_BY_KIND.get(source.kind, ())} if section == "attrs" else set()
    )
    keys = sorted(set(a) | set(b), key=str.lower)
    return [
        k
        for k in keys
        if sorted(a.get(k, [])) != sorted(b.get(k, [])) or (k in a) != (k in b)
        if k.lower() not in hidden and not (section == "attrs" and k.lower().endswith("timestamp"))
    ]


def _expand(source: Snapshot, receiver: Snapshot, picks: list[Pick]) -> list[Pick]:
    out: list[Pick] = []
    for pick in picks:
        if pick.section not in SECTIONS[source.kind]:
            raise ValueError(
                tr(
                    "Section {section} does not apply to {kind}",
                    section=pick.section,
                    kind=source.kind,
                )
            )
        if pick.key == ALL:
            out += [Pick(pick.section, k) for k in _differing(source, receiver, pick.section)]
        else:
            out.append(pick)
    return list(dict.fromkeys(out))


def _attr_changes(
    source: Snapshot, receiver: Snapshot, picks: list[Pick], plan: Plan
) -> dict[str, list[str]]:
    src, dst = source.sections["attrs"], receiver.sections["attrs"]
    changes: dict[str, list[str]] = {}
    for pick in picks:
        name = pick.key
        reason = deny_reason(name, kind=source.kind, copying=True)
        if reason is not None:
            plan.notes.append(t("blk.not_aligned", attr=_label(name, source.kind), reason=reason))
            continue
        if SUPPRESSED in src.get(name, []):
            plan.notes.append(t("blk.not_readable", attr=_label(name, source.kind)))
            continue
        current = changes.get(name, list(dst.get(name, [])))
        if pick.value is None:
            new = list(src.get(name, []))
        elif pick.value in src.get(name, []):
            new = current if pick.value in current else [*current, pick.value]
        elif pick.value in current:
            new = [v for v in current if v != pick.value]
        else:
            plan.notes.append(
                t("blk.value_nowhere", attr=_label(name, source.kind), value=pick.value)
            )
            continue
        if sorted(new) != sorted(dst.get(name, [])):
            changes[name] = new
        else:
            changes.pop(name, None)
    if COS_ATTR in changes and source.kind == "account":
        names = changes[COS_ATTR]
        missing = [n for n in names if n not in receiver.cos_ids]
        if missing:
            plan.notes.append(
                t("blk.cos_missing", names=", ".join(missing), profile=receiver.profile.name)
            )
            del changes[COS_ATTR]
    return changes


def _attrs_step(source: Snapshot, receiver: Snapshot, changes: dict[str, list[str]]) -> Step:
    dst = receiver.sections["attrs"]
    written = dict(changes)
    if COS_ATTR in written:
        written[COS_ATTR] = [receiver.cos_ids[n] for n in written[COS_ATTR]]
    previous = {n: dst.get(n, []) for n in changes}
    if receiver.kind == "account":

        def run(c: SoapClient) -> None:
            api.modify_account(c, receiver.id, written, copying=True)
    elif receiver.kind == "cos":

        def run(c: SoapClient) -> None:
            api.modify_cos(c, receiver.id, written)
    else:

        def run(c: SoapClient) -> None:
            api.modify_dl(c, receiver.id, written)

    api.attr_elements(written, kind=receiver.kind, copying=True)  # validate now
    return Step(
        PlannedChange(
            f"align.{receiver.kind}.attrs",
            receiver.name,
            t("blk.set_like", n=len(changes), name=receiver.name, source=source.name),
            tuple(change_line(n, previous[n], v, receiver.kind) for n, v in changes.items()),
            {
                "id": receiver.id,
                "source": f"{source.name} ({source.profile.name})",
                "attrs": written,
                "previous": previous,
            },
        ),
        run=run,
        rollback=restore_note(previous, receiver.kind),
    )


def _grantee_kind(gt: str) -> str:
    shown = t(f"account.access.gt.{gt}")
    return gt if shown.startswith("account.access.gt.") else shown


def _same_server(a: Snapshot, b: Snapshot) -> bool:
    return a.profile.id == b.profile.id or (a.profile.host.lower() == b.profile.host.lower())


def _alias_steps(source: Snapshot, receiver: Snapshot, picks: list[Pick], plan: Plan) -> None:
    src, dst = source.sections["aliases"], receiver.sections["aliases"]
    for pick in picks:
        alias = acc_api.validate_email(pick.key, "alias")
        if alias in src and alias not in dst:
            if _same_server(source, receiver):
                plan.steps.append(
                    Step(
                        PlannedChange(
                            "account.alias.remove",
                            source.name,
                            t("blk.alias_move", alias=alias, name=source.name),
                            (alias,),
                            {"account_id": source.id, "alias": alias},
                        ),
                        run=lambda c, a=alias: acc_api.remove_alias(c, source.id, a),
                        rollback=t("blk.alias_add_again", alias=alias, name=source.name),
                    )
                )
            plan.steps.append(
                Step(
                    PlannedChange(
                        "account.alias.add",
                        receiver.name,
                        t("blk.alias_add", alias=alias, name=receiver.name),
                        (alias,),
                        {"account_id": receiver.id, "alias": alias},
                    ),
                    run=lambda c, a=alias: acc_api.add_alias(c, receiver.id, a),
                    rollback=t("blk.alias_remove", alias=alias, name=receiver.name),
                )
            )
        elif alias in dst and alias not in src:
            plan.steps.append(
                Step(
                    PlannedChange(
                        "account.alias.remove",
                        receiver.name,
                        t("blk.alias_remove", alias=alias, name=receiver.name),
                        (alias,),
                        {"account_id": receiver.id, "alias": alias},
                    ),
                    run=lambda c, a=alias: acc_api.remove_alias(c, receiver.id, a),
                    rollback=t("blk.alias_add_again", alias=alias, name=receiver.name),
                )
            )
        else:
            plan.notes.append(t("blk.alias_nothing", alias=alias))


def _membership_steps(
    client: SoapClient, source: Snapshot, receiver: Snapshot, picks: list[Pick], plan: Plan
) -> None:
    src, dst = source.sections["memberships"], receiver.sections["memberships"]
    account = acc_api.Account(
        receiver.name, receiver.id, {"zimbraMailAlias": list(receiver.sections["aliases"])}
    )
    for pick in picks:
        name = pick.key
        in_src = name in src and not src[name]  # direct memberships only
        in_dst = name in dst and not dst[name]
        if src.get(name) or dst.get(name):
            plan.notes.append(t("blk.list_via", list=name))
            continue
        if in_src and not in_dst:
            try:
                dl = acc_api.get_distribution_list(client, name)
            except DiamanteError as exc:
                plan.notes.append(
                    t("blk.list_missing_err", list=name, profile=receiver.profile.name, error=exc)
                )
                continue
            if not dl.id:
                plan.notes.append(t("blk.list_missing", list=name, profile=receiver.profile.name))
                continue
            plan.steps.append(
                Step(
                    PlannedChange(
                        "account.dl.add",
                        receiver.name,
                        t("onp.list_add", address=receiver.name, list=dl.name),
                        (receiver.name,),
                        {"dl_id": dl.id, "dl": dl.name},
                    ),
                    run=lambda c, d=dl: acc_api.add_dl_members(c, d.id, [receiver.name]),
                    rollback=t("plan.dl.undo_add", name=receiver.name, list=dl.name),
                )
            )
        elif in_dst and not in_src:
            step = _dl_remove_step(account, acc_api.get_distribution_list(client, name))
            if step is None:
                plan.notes.append(t("plan.dl.not_direct", list=name))
            else:
                plan.steps.append(step)
        else:
            plan.notes.append(t("blk.list_nothing", list=name))


def _member_steps(source: Snapshot, receiver: Snapshot, picks: list[Pick], plan: Plan) -> None:
    src, dst = source.sections["members"], receiver.sections["members"]
    add = [p.key for p in picks if p.key in src and p.key not in dst]
    remove = [p.key for p in picks if p.key in dst and p.key not in src]
    if add:
        plan.steps.append(
            Step(
                PlannedChange(
                    "align.dl.members.add",
                    receiver.name,
                    t("dlp.members.add", n=len(add), name=receiver.name),
                    tuple(add),
                    {"dl_id": receiver.id, "members": add},
                ),
                run=lambda c: acc_api.add_dl_members(c, receiver.id, add),
                rollback=t("plan.dl.undo_add", name=", ".join(add), list=receiver.name),
            )
        )
    if remove:
        plan.steps.append(
            Step(
                PlannedChange(
                    "align.dl.members.remove",
                    receiver.name,
                    t("dlp.members.remove", n=len(remove), name=receiver.name),
                    tuple(remove),
                    {"dl_id": receiver.id, "members": remove},
                ),
                run=lambda c: acc_api.remove_dl_members(c, receiver.id, remove),
                rollback=t("plan.dl.again", members=", ".join(remove), list=receiver.name),
            )
        )


@contextmanager
def _as_owner(client: SoapClient, account: str) -> Iterator[SoapClient]:
    with DelegatedClient(client, account) as session:
        yield session


def _grant(c: SoapClient, receiver: Snapshot, share: Share, old: Share | None) -> None:
    with _as_owner(c, receiver.name) as session:
        folder_id, _ = api.folder_by_path(session, share.folder_path)
        if old is not None:
            api.revoke_folder(session, old.folder_id or folder_id, old.grantee_id)
        api.grant_folder(session, folder_id, share.grantee_type, share.grantee_name, share.rights)


def _revoke(c: SoapClient, receiver: Snapshot, old: Share) -> None:
    with _as_owner(c, receiver.name) as session:
        api.revoke_folder(session, old.folder_id, old.grantee_id)


def _share_steps(source: Snapshot, receiver: Snapshot, picks: list[Pick], plan: Plan) -> None:
    if not receiver.profile.use_admin:
        raise ValueError(t("blk.err.shares_admin"))
    for pick in picks:
        new, old = source.shares.get(pick.key), receiver.shares.get(pick.key)
        delegated = t("shp.delegated", name=receiver.name)
        if new is not None and (old is None or old.rights != new.rights):
            what = "blk.share_change" if old else "blk.share_give"
            plan.steps.append(
                Step(
                    PlannedChange(
                        "align.calendar.grant",
                        receiver.name,
                        t(what, share=pick.key, level=rights_text(new.rights)) + f" {delegated}",
                        (
                            t(
                                "shp.line.grant",
                                where=new.folder_path,
                                kind=_grantee_kind(new.grantee_type),
                                who=new.grantee_name,
                                level=rights_text(new.rights),
                            ),
                        ),
                        {
                            "folder": new.folder_path,
                            "grantee_type": new.grantee_type,
                            "grantee": new.grantee_name,
                            "rights": new.rights,
                            "previous": old.rights if old else "",
                        },
                    ),
                    run=lambda c, n=new, o=old: _grant(c, receiver, n, o),
                    rollback=(
                        t("shp.back", level=rights_text(old.rights), who=old.grantee_name)
                        if old
                        else t("blk.share_revoke", share=pick.key)
                    ),
                )
            )
        elif old is not None and new is None:
            if not old.grantee_id:
                plan.notes.append(t("blk.share_no_id", share=pick.key))
                continue
            plan.steps.append(
                Step(
                    PlannedChange(
                        "align.calendar.revoke",
                        receiver.name,
                        t("blk.share_revoke", share=pick.key) + f" {delegated}",
                        (
                            t(
                                "shp.line.revoke",
                                where=old.folder_path,
                                who=old.grantee_name,
                                level=rights_text(old.rights),
                            ),
                        ),
                        {
                            "folder": old.folder_path,
                            "grantee": old.grantee_name,
                            "previous": old.rights,
                        },
                    ),
                    run=lambda c, o=old: _revoke(c, receiver, o),
                    rollback=t(
                        "shp.again",
                        level=rights_text(old.rights),
                        where=old.folder_path,
                        who=old.grantee_name,
                    ),
                )
            )
        else:
            plan.notes.append(t("blk.share_nothing", share=pick.key))


def plan_align(
    client: SoapClient | None, source: Snapshot, receiver: Snapshot, picks: list[Pick]
) -> Plan:
    """The steps that make ``receiver`` like ``source`` for the chosen rows.

    ``client`` is a session on the receiver's profile (to look lists up by name)."""
    if source.kind != receiver.kind:
        raise ValueError(t("blk.err.kind"))
    if source.profile.id == receiver.profile.id and source.name.lower() == receiver.name.lower():
        raise ValueError(t("blk.err.itself", name=receiver.name))
    plan = Plan(
        title=t(
            "blk.align.title",
            name=receiver.name,
            profile=receiver.profile.name,
            source=source.name,
            source_profile=source.profile.name,
        ),
        account=receiver.name,
    )
    expanded = _expand(source, receiver, picks)
    by_section: dict[str, list[Pick]] = {}
    for pick in expanded:
        by_section.setdefault(pick.section, []).append(pick)
    if "attrs" in by_section:
        changes = _attr_changes(source, receiver, by_section["attrs"], plan)
        if changes:
            plan.steps.append(_attrs_step(source, receiver, changes))
    if "aliases" in by_section:
        _alias_steps(source, receiver, by_section["aliases"], plan)
    if "memberships" in by_section:
        if client is None:
            raise ValueError(t("blk.err.connection"))
        _membership_steps(client, source, receiver, by_section["memberships"], plan)
    if "members" in by_section:
        _member_steps(source, receiver, by_section["members"], plan)
    if any(p.section == "owners" for p in picks):
        plan.notes.append(t("blk.owners"))
    if "shares" in by_section:
        _share_steps(source, receiver, by_section["shares"], plan)
    return plan


def check_receivers(source: Snapshot, receivers: list[Snapshot], picks: list[Pick]) -> None:
    """An alias can be moved to one account of the same server only."""
    alias_picks = [p for p in picks if p.section == "aliases"]
    if not alias_picks:
        return
    same = [r for r in receivers if _same_server(source, r)]
    if len(same) > 1:
        raise ValueError(t("blk.err.alias_one"))


# --------------------------------------------------------------------------- sessions
@dataclass(frozen=True)
class Target:
    profile: Profile
    name: str


class Sessions:
    """One logged-in client per profile, closed together."""

    def __init__(
        self,
        password_for: Callable[[Profile], str],
        client_factory: Callable[[Profile, Callable[[], str]], SoapClient] = SoapClient,
    ) -> None:
        self._password_for = password_for
        self._factory = client_factory
        self._clients: dict[str, SoapClient] = {}

    def get(self, profile: Profile) -> SoapClient:
        client = self._clients.get(profile.id)
        if client is None:
            client = self._factory(profile, lambda p=profile: self._password_for(p))
            self._clients[profile.id] = client
            client.login()
        return client

    def close(self) -> None:
        for client in self._clients.values():
            client.close()
        self._clients.clear()

    def __enter__(self) -> Sessions:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


@dataclass
class ReceiverPlan:
    target: Target
    plan: Plan | None
    error: str = ""


def read_all(
    sessions: Sessions, kind: str, source: Target, receivers: list[Target]
) -> tuple[Snapshot, list[Snapshot]]:
    if kind not in KINDS:
        raise ValueError(tr("Unknown object kind: {kind}", kind=kind))
    if not receivers:
        raise ValueError(t("blk.err.receiver"))
    snap = read_snapshot(sessions.get(source.profile), source.profile, kind, source.name)
    others = [read_snapshot(sessions.get(r.profile), r.profile, kind, r.name) for r in receivers]
    return snap, others


def plan_all(
    sessions: Sessions, source: Snapshot, receivers: list[Snapshot], picks: list[Pick]
) -> list[ReceiverPlan]:
    if not picks:
        raise ValueError(t("blk.err.rows"))
    check_receivers(source, receivers, picks)
    out = []
    for r in receivers:
        target = Target(r.profile, r.name)
        try:
            out.append(ReceiverPlan(target, plan_align(sessions.get(r.profile), source, r, picks)))
        except ValueError as exc:
            out.append(ReceiverPlan(target, None, str(exc)))
    return out
