"""Account changes as plans: ordered steps, each a PlannedChange run through
``diamante.core.writes.execute`` (write mode, dry run, audit log).

A plan is built from the account's *current* state (read-only calls), shown to the user,
then run. The dry run walks exactly the same steps and records them without sending
anything. Execution stops at the first failing step; the remaining steps are reported as
not run. Each step carries a rollback note (how to undo it by hand).
"""

from __future__ import annotations

import secrets as pysecrets
import string
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from diamante.core.audit import AuditLog
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t, tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.writes import (
    RESULT_DRY_RUN,
    RESULT_OK,
    PlannedChange,
    execute,
    require_write_mode,
)
from diamante.modules.accounts import api, text

NOT_RUN = "not-run"
LOCK_STATUSES = ("locked", "closed", "maintenance")
GENERATED_PASSWORD_LENGTH = 20


@dataclass
class Step:
    change: PlannedChange
    run: Callable[[SoapClient], object]
    rollback: str = ""


@dataclass
class Plan:
    title: str
    account: str
    steps: list[Step] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # information, nothing is changed

    def as_change(self) -> PlannedChange:
        """The whole plan as one PlannedChange, for confirmation dialogs."""
        lines: list[str] = []
        for i, step in enumerate(self.steps, start=1):
            lines.append(f"{i}. {step.change.summary}")
            lines += [f"     {line}" for line in step.change.lines]
            if step.rollback:
                lines.append(f"     {t('plan.undo')}: {step.rollback}")
        lines += [f"{t('plan.note')}: {n}" for n in self.notes]
        return PlannedChange(
            action="account.plan", target=self.account, summary=self.title, lines=tuple(lines)
        )


@dataclass(frozen=True)
class StepResult:
    summary: str
    result: str  # ok | dry-run | error: ... | not-run
    rollback: str = ""
    message: str = ""  # e.g. password policy warning


def run_plan(
    client: SoapClient | None,
    profile: Profile,
    plan: Plan,
    *,
    dry_run: bool,
    audit: AuditLog | None = None,
) -> list[StepResult]:
    """Run every step in order (``client`` may be None for a dry run)."""
    if not plan.steps:
        return []
    if not dry_run:
        require_write_mode(profile)
    results: list[StepResult] = []
    failed = False
    for step in plan.steps:
        if failed:
            results.append(StepResult(step.change.summary, NOT_RUN, step.rollback))
            continue
        outcome: list[object] = []

        def run(step: Step = step, outcome: list[object] = outcome) -> None:
            assert client is not None  # dry runs never call this
            outcome.append(step.run(client))

        try:
            label = execute(profile, step.change, run, dry_run=dry_run, audit=audit)
        except DiamanteError as exc:
            failed = True
            results.append(
                StepResult(step.change.summary, f"error: {redact(str(exc))}", step.rollback)
            )
            continue
        message = outcome[0] if outcome and isinstance(outcome[0], str) else ""
        results.append(StepResult(step.change.summary, label, step.rollback, message))
    return results


def plan_succeeded(results: list[StepResult]) -> bool:
    return all(r.result in (RESULT_OK, RESULT_DRY_RUN) for r in results)


def result_text(result: str) -> str:
    """A step result in words: done, simulated, not run, or the error."""
    if result in (RESULT_OK, RESULT_DRY_RUN, NOT_RUN):
        return t(f"plan.result.{result}")
    if result.startswith("error: "):
        return t("plan.result.error", error=result[len("error: ") :])
    return result


# --------------------------------------------------------------------------- helpers
def _show(values: list[str] | str | None, attr: str = "", kind: str = "account") -> str:
    """Values in words (``attr`` gives their meaning); "(empty)" when there is none."""
    if values is None or values == [] or values == "":
        return t("plan.empty")
    items = values if isinstance(values, list) else [values]
    return ", ".join(text.value_any(attr, v, kind) if attr else v for v in items)


def _label(attr: str, kind: str = "account") -> str:
    """An attribute's name in words (the raw name when Diamante has no label for it)."""
    return text.label_any(attr, kind)


def change_line(attr: str, before: list[str] | str, after: list[str] | str, kind: str) -> str:
    """One attribute change in words: "Label: old → new"."""
    return f"{_label(attr, kind)}: {_show(before, attr, kind)} → {_show(after, attr, kind)}"


def restore_note(previous: dict[str, list[str]], kind: str = "account") -> str:
    """How to undo attribute changes by hand, in words."""
    return t(
        "plan.restore",
        values="; ".join(f"{_label(n, kind)} = {_show(v, n, kind)}" for n, v in previous.items()),
    )


def _modify_step(
    account: api.Account,
    action: str,
    summary: str,
    attrs: dict[str, api.AttrValue],
    cos_names: dict[str, str] | None = None,
) -> Step:
    api.attr_list(attrs)  # validate now, not at run time

    def shown(values: api.AttrValue, name: str) -> str:
        if name == "zimbraCOSId" and cos_names:  # classes of service by name
            items = values if isinstance(values, list) else ([values] if values else [])
            return ", ".join(cos_names.get(v, v) for v in items) or t("plan.cos_default")
        return _show(values, name)

    lines = tuple(
        f"{_label(name)}: {shown(account.values(name), name)} → {shown(value, name)}"
        for name, value in attrs.items()
    )
    previous = {name: account.values(name) for name in attrs}
    rollback = "; ".join(f"{_label(n)} = {shown(v, n)}" for n, v in previous.items())
    return Step(
        change=PlannedChange(
            action=action,
            target=account.name,
            summary=summary,
            lines=lines,
            details={"account_id": account.id, "attrs": attrs, "previous": previous},
        ),
        run=lambda c: api.modify_account(c, account.id, attrs),
        rollback=t("plan.restore", values=rollback),
    )


def generate_password(length: int = GENERATED_PASSWORD_LENGTH) -> str:
    """Random password with letters, digits and symbols (``secrets`` module)."""
    alphabet = string.ascii_letters + string.digits + "-_.!@#%+="
    while True:
        pw = "".join(pysecrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in pw)
            and any(c.isupper() for c in pw)
            and any(c.isdigit() for c in pw)
            and any(not c.isalnum() for c in pw)
        ):
            return pw


# --------------------------------------------------------------------------- single changes
def _create(
    client: SoapClient, name: str, password: str | None, attrs: dict[str, api.AttrValue]
) -> None:
    api.create_account(client, name, password, attrs)


def plan_create(
    name: str,
    *,
    password: str | None,
    attrs: dict[str, api.AttrValue],
    cos_name: str | None = None,
) -> Plan:
    name = api.validate_email(name, "account")
    api.attr_list(attrs)
    lines = [f"{_label(k)}: {_show(v, k)}" for k, v in attrs.items() if k != "zimbraCOSId"]
    if cos_name:
        lines.append(f"{_label('zimbraCOSId')}: {cos_name}")
    lines.append(t("plan.password_set" if password else "plan.password_none"))
    step = Step(
        change=PlannedChange(
            action="account.create",
            target=name,
            summary=t("plan.create", name=name),
            lines=tuple(lines),
            details={"attrs": attrs, "password_set": bool(password)},
        ),
        run=lambda c: _create(c, name, password, attrs),
        rollback=t("plan.create.undo", name=name),
    )
    return Plan(title=t("plan.create.title", name=name), account=name, steps=[step])


def plan_modify(
    account: api.Account,
    attrs: dict[str, api.AttrValue],
    cos_names: dict[str, str] | None = None,
) -> Plan:
    changed = {
        k: v
        for k, v in attrs.items()
        if (v if isinstance(v, list) else ([v] if v else [])) != account.values(k)
    }
    plan = Plan(title=t("plan.modify.title", name=account.name), account=account.name)
    if changed:
        plan.steps.append(
            _modify_step(
                account, "account.modify", t("plan.modify", name=account.name), changed, cos_names
            )
        )
    else:
        plan.notes.append(t("plan.already_set"))
    return plan


def plan_rename(account: api.Account, new_name: str) -> Plan:
    """Give the account a new address (RenameAccount); the old one is not kept as an
    alias unless the administrator adds it."""
    new_name = api.validate_email(new_name.strip().lower(), "account")
    plan = Plan(title=t("plan.rename.title", name=account.name), account=new_name)
    if new_name == account.name.lower():
        plan.notes.append(t("plan.already_set"))
        return plan
    plan.steps.append(
        Step(
            change=PlannedChange(
                action="account.rename",
                target=account.name,
                summary=t("plan.rename", name=account.name, new=new_name),
                lines=(
                    t("plan.rename.line", old=account.name, new=new_name),
                    t("plan.rename.aliases", count=len(account.aliases)),
                ),
                details={"account_id": account.id, "old": account.name, "new": new_name},
            ),
            run=lambda c: api.rename_account(c, account.id, new_name),
            rollback=t("plan.rename.undo", new=new_name, old=account.name),
        )
    )
    plan.notes.append(t("plan.rename.note", old=account.name))
    return plan


def plan_delete(account: api.Account) -> Plan:
    """Delete the account and its mailbox (DeleteAccount). Cannot be undone."""
    plan = Plan(title=t("plan.delete.title", name=account.name), account=account.name)
    plan.steps.append(
        Step(
            change=PlannedChange(
                action="account.delete",
                target=account.name,
                summary=t("plan.delete", name=account.name),
                lines=(
                    t("plan.delete.mailbox"),
                    *(f"{t('plan.delete.alias')}: {a}" for a in sorted(account.aliases)),
                ),
                details={"account_id": account.id, "aliases": sorted(account.aliases)},
            ),
            run=lambda c: api.delete_account(c, account.id),
            rollback=t("plan.delete.undo"),
        )
    )
    plan.notes.append(t("plan.delete.note"))
    return plan


def plan_status(account: api.Account, status: str) -> Plan:
    if status not in api.STATUSES:
        raise ValueError(tr("Unknown account status: {status}", status=status))
    new = text.value_text("zimbraAccountStatus", status)
    plan = Plan(title=t("plan.status.title", name=account.name, status=new), account=account.name)
    if account.status == status:
        plan.notes.append(t("plan.status.already", status=new))
        return plan
    old = text.value_text("zimbraAccountStatus", account.status) if account.status else "?"
    plan.steps.append(
        _modify_step(
            account,
            f"account.status.{status}",
            t("plan.status", old=old, new=new),
            {"zimbraAccountStatus": status},
        )
    )
    return plan


LOCKOUT_ATTRS = ("zimbraPasswordLockoutFailureTime", "zimbraPasswordLockoutLockedTime")


def plan_unlock(account: api.Account) -> Plan:
    """Status back to active and, if recorded, the failed logins and lockout time cleared
    (so the count of failed logins starts again). Carbonio sets the "lockout" status by
    itself and documents no unlock request: this is the Zimbra way, not yet verified on
    a real server (open point 26)."""
    plan = Plan(title=t("plan.unlock.title", name=account.name), account=account.name)
    changes: dict[str, api.AttrValue] = {}
    if account.status != "active":
        changes["zimbraAccountStatus"] = "active"
    for name in LOCKOUT_ATTRS:
        if account.values(name):
            changes[name] = ""
    if not changes:
        plan.notes.append(t("plan.unlock.nothing"))
        return plan
    parts = []
    if "zimbraAccountStatus" in changes:
        old = text.value_text("zimbraAccountStatus", account.status) if account.status else "?"
        parts.append(
            t("plan.status", old=old, new=text.value_text("zimbraAccountStatus", "active"))
        )
    if any(n in changes for n in LOCKOUT_ATTRS):
        failures = len(account.values("zimbraPasswordLockoutFailureTime"))
        parts.append(t("plan.unlock.clear", n=failures))
    plan.steps.append(_modify_step(account, "account.unlock", "; ".join(parts), changes))
    return plan


def plan_aliases(account: api.Account, add: list[str], remove: list[str]) -> Plan:
    plan = Plan(title=t("plan.aliases.title", name=account.name), account=account.name)
    current = {a.lower() for a in account.aliases}
    for alias in dict.fromkeys(api.validate_email(a, "alias") for a in add):
        if alias.lower() in current:
            plan.notes.append(t("plan.alias.already", alias=alias))
            continue
        plan.steps.append(
            Step(
                PlannedChange(
                    "account.alias.add",
                    account.name,
                    t("plan.alias.add", alias=alias),
                    (alias,),
                    {"account_id": account.id, "alias": alias},
                ),
                run=lambda c, a=alias: api.add_alias(c, account.id, a),
                rollback=t("plan.alias.remove", alias=alias),
            )
        )
    for alias in dict.fromkeys(api.validate_email(a, "alias") for a in remove):
        if alias.lower() not in current:
            plan.notes.append(t("plan.alias.not", alias=alias, name=account.name))
            continue
        plan.steps.append(
            Step(
                PlannedChange(
                    "account.alias.remove",
                    account.name,
                    t("plan.alias.remove", alias=alias),
                    (alias,),
                    {"account_id": account.id, "alias": alias},
                ),
                run=lambda c, a=alias: api.remove_alias(c, account.id, a),
                rollback=t("plan.alias.again", alias=alias),
            )
        )
    return plan


def _dl_remove_step(account: api.Account, dl: api.DistributionListRef) -> Step | None:
    """Remove every address of the account that is really a member of ``dl``."""
    present = [m for m in dl.members if m.lower() in account.addresses]
    if not present:
        return None
    return Step(
        PlannedChange(
            "account.dl.remove",
            account.name,
            t("plan.dl.remove", list=dl.name),
            tuple(present),
            {"dl_id": dl.id, "dl": dl.name, "members": present},
        ),
        run=lambda c: api.remove_dl_members(c, dl.id, present),
        rollback=t("plan.dl.again", members=", ".join(present), list=dl.name),
    )


def plan_lists(client: SoapClient, account: api.Account, add: list[str], remove: list[str]) -> Plan:
    """Add the account to / remove it from distribution lists (by list address)."""
    plan = Plan(title=t("plan.lists.title", name=account.name), account=account.name)
    for name in dict.fromkeys(api.validate_email(n, "list") for n in add):
        dl = api.get_distribution_list(client, name)
        if any(m.lower() in account.addresses for m in dl.members):
            plan.notes.append(t("plan.dl.already", list=dl.name))
            continue
        plan.steps.append(
            Step(
                PlannedChange(
                    "account.dl.add",
                    account.name,
                    t("plan.dl.add", list=dl.name),
                    (account.name,),
                    {"dl_id": dl.id, "dl": dl.name},
                ),
                run=lambda c, d=dl: api.add_dl_members(c, d.id, [account.name]),
                rollback=t("plan.dl.undo_add", name=account.name, list=dl.name),
            )
        )
    for name in dict.fromkeys(api.validate_email(n, "list") for n in remove):
        step = _dl_remove_step(account, api.get_distribution_list(client, name))
        if step is None:
            plan.notes.append(t("plan.dl.not_direct", list=name))
        else:
            plan.steps.append(step)
    return plan


def plan_password(account: api.Account, new_password: str, *, must_change: bool) -> Plan:
    if not new_password:
        raise ValueError(t("plan.err.empty_password"))
    plan = Plan(title=t("plan.password.title", name=account.name), account=account.name)
    plan.steps.append(
        Step(
            PlannedChange(
                "account.password",
                account.name,
                t("plan.password"),
                (t("plan.password_hidden"),),
                {"account_id": account.id},
            ),
            run=lambda c: api.set_password(c, account.id, new_password),
            rollback=t("plan.password.undo"),
        )
    )
    if must_change and account.get("zimbraPasswordMustChange") != "TRUE":
        plan.steps.append(
            _modify_step(
                account,
                "account.modify",
                t("plan.password.must_change"),
                {"zimbraPasswordMustChange": "TRUE"},
            )
        )
    return plan


# --------------------------------------------------------------------------- offboarding
@dataclass(frozen=True)
class OffboardingOptions:
    status: str | None = "locked"  # None: leave the status alone
    hide_in_gal: bool = True
    remove_from_lists: bool = True
    forward_to: str | None = None
    keep_local_copy: bool = True
    auto_reply: str | None = None
    remove_aliases: bool = False
    note: str | None = None


def plan_offboarding(client: SoapClient, account: api.Account, options: OffboardingOptions) -> Plan:
    """Read the account's lists and build the offboarding steps (nothing is changed here)."""
    plan = Plan(title=t("plan.offboarding.title", name=account.name), account=account.name)
    if options.status:
        if options.status not in LOCK_STATUSES:
            raise ValueError(
                tr("Offboarding status must be one of {value}", value=", ".join(LOCK_STATUSES))
            )
        plan.steps += plan_status(account, options.status).steps
    if options.hide_in_gal and account.get("zimbraHideInGal") != "TRUE":
        plan.steps.append(
            _modify_step(account, "account.modify", t("plan.hide"), {"zimbraHideInGal": "TRUE"})
        )
    if options.forward_to:
        target = api.validate_email(options.forward_to, tr("forwarding address"))
        # The user-level forwarding pair (pref address + "do not keep a local copy").
        attrs: dict[str, api.AttrValue] = {
            "zimbraPrefMailForwardingAddress": target,
            "zimbraPrefMailLocalDeliveryDisabled": "FALSE" if options.keep_local_copy else "TRUE",
        }
        plan.steps.append(
            _modify_step(account, "account.modify", t("plan.forward_to", address=target), attrs)
        )
    if options.auto_reply:
        plan.steps.append(
            _modify_step(
                account,
                "account.modify",
                t("plan.auto_reply"),
                {
                    "zimbraPrefOutOfOfficeReplyEnabled": "TRUE",
                    "zimbraPrefOutOfOfficeReply": options.auto_reply,
                },
            )
        )
    if options.note:
        plan.steps.append(
            _modify_step(
                account,
                "account.modify",
                t("plan.note_add"),
                {"zimbraNotes": options.note},
            )
        )
    if options.remove_from_lists:
        for membership in api.account_membership(client, account.name):
            if not membership.direct:
                plan.notes.append(t("plan.dl.via", list=membership.name, via=membership.via))
                continue
            if membership.dynamic:
                plan.notes.append(t("plan.dl.dynamic", list=membership.name))
                continue
            step = _dl_remove_step(account, api.get_distribution_list(client, membership.name))
            if step is None:
                plan.notes.append(t("plan.dl.no_member", list=membership.name))
            else:
                plan.steps.append(step)
    if options.remove_aliases:
        plan.steps += plan_aliases(account, [], account.aliases).steps
    if not plan.steps:
        plan.notes.append(t("plan.nothing"))
    return plan


# --------------------------------------------------------------------------- mail handling
# Booleans the server treats as FALSE when the attribute is not set.
_FALSE_WHEN_UNSET = frozenset(
    {
        "zimbraPrefOutOfOfficeReplyEnabled",
        "zimbraPrefOutOfOfficeExternalReplyEnabled",
        "zimbraPrefMailLocalDeliveryDisabled",
    }
)


def _bool(value: bool) -> str:
    return "TRUE" if value else "FALSE"


def to_gentime(when: datetime) -> str:
    """Aware or naive (local) datetime -> LDAP generalized time in UTC."""
    if when.tzinfo is None:
        when = when.astimezone()
    return when.astimezone(UTC).strftime("%Y%m%d%H%M%SZ")


def _changed(account: api.Account, attrs: dict[str, api.AttrValue]) -> dict[str, api.AttrValue]:
    out: dict[str, api.AttrValue] = {}
    for name, value in attrs.items():
        wanted = value if isinstance(value, list) else ([value] if value else [])
        current = account.values(name)
        if name in _FALSE_WHEN_UNSET and not current:
            current = ["FALSE"]
        if wanted != current:
            out[name] = value
    return out


def _single_modify(account: api.Account, action: str, title: str, attrs: dict) -> Plan:
    plan = Plan(title=f"{title}: {account.name}", account=account.name)
    changed = _changed(account, attrs)
    if changed:
        plan.steps.append(_modify_step(account, action, title, changed))
    else:
        plan.notes.append(t("plan.already_set"))
    return plan


@dataclass(frozen=True)
class OutOfOffice:
    enabled: bool
    reply: str = ""
    start: datetime | None = None  # replies only after this moment
    end: datetime | None = None  # replies only before this moment
    external_enabled: bool = False
    external_reply: str = ""


def plan_out_of_office(account: api.Account, ooo: OutOfOffice) -> Plan:
    """Automatic reply with optional dates (zimbraPrefOutOfOffice* attributes)."""
    if ooo.enabled and not ooo.reply.strip():
        raise ValueError(t("plan.err.ooo_text"))
    if ooo.external_enabled and not ooo.external_reply.strip():
        raise ValueError(t("plan.err.ooo_external"))
    if ooo.start and ooo.end and ooo.end <= ooo.start:
        raise ValueError(t("plan.err.ooo_dates"))
    attrs: dict[str, api.AttrValue] = {
        "zimbraPrefOutOfOfficeReplyEnabled": _bool(ooo.enabled),
        "zimbraPrefOutOfOfficeReply": ooo.reply.strip(),
        "zimbraPrefOutOfOfficeFromDate": to_gentime(ooo.start) if ooo.start else "",
        "zimbraPrefOutOfOfficeUntilDate": to_gentime(ooo.end) if ooo.end else "",
        "zimbraPrefOutOfOfficeExternalReplyEnabled": _bool(ooo.external_enabled),
        "zimbraPrefOutOfOfficeExternalReply": ooo.external_reply.strip(),
    }
    return _single_modify(account, "account.out_of_office", t("account.tab.ooo"), attrs)


def plan_forwarding(
    account: api.Account, forward_to: list[str], *, keep_copy: bool, hidden: list[str]
) -> Plan:
    """User forwarding (shown in the user's settings), local copy and hidden forwarding
    (zimbraMailForwardingAddress, set by administrators, not shown to the user)."""
    own = account.addresses
    targets = [api.validate_email(a, tr("forwarding address")) for a in forward_to]
    hidden_targets = [api.validate_email(a, tr("forwarding address")) for a in hidden]
    for address in targets + hidden_targets:
        if address.lower() in own:
            raise ValueError(t("plan.err.own_address", address=address))
    if not keep_copy and not targets and not hidden_targets:
        raise ValueError(t("plan.err.keep_copy"))
    attrs: dict[str, api.AttrValue] = {
        # cs_emailp: one value, addresses separated by commas
        "zimbraPrefMailForwardingAddress": ",".join(targets),
        "zimbraPrefMailLocalDeliveryDisabled": _bool(not keep_copy),
        "zimbraMailForwardingAddress": hidden_targets,
    }
    return _single_modify(account, "account.forwarding", t("account.tab.forwarding"), attrs)


def _right(right: str) -> str:
    """A send right in words (its system name when Diamante has no label for it)."""
    shown = t(f"account.rights.{right}")
    return right if shown.startswith("account.rights.") else shown


def _grant_step(account: str, grantee: str, right: str) -> Step:
    return Step(
        change=PlannedChange(
            action="account.send_right.grant",
            target=account,
            summary=t("plan.right.grant", grantee=grantee, right=_right(right)),
            lines=(
                t("plan.right.grant_line", right=_right(right), account=account, grantee=grantee),
            ),
            details={"grantee": grantee, "grantee_type": "usr", "right": right},
        ),
        run=lambda c: api.grant_send_right(c, account, grantee, right),
        rollback=t("plan.right.revoke_undo", grantee=grantee, right=_right(right)),
    )


def _revoke_step(account: str, grant: api.SendGrant) -> Step:
    right = _right(grant.right) + (f" ({t('plan.right.denied')})" if grant.deny else "")
    return Step(
        change=PlannedChange(
            action="account.send_right.revoke",
            target=account,
            summary=t("plan.right.revoke", grantee=grant.grantee, right=right),
            lines=(
                t("plan.right.revoke_line", right=right, account=account, grantee=grant.grantee),
            ),
            details={
                "grantee": grant.grantee,
                "grantee_type": grant.grantee_type,
                "right": grant.right,
                "deny": grant.deny,
            },
        ),
        run=lambda c: api.revoke_send_right(
            c, account, grant.grantee, grant.right, grant.grantee_type, deny=grant.deny
        ),
        rollback=t("plan.right.again", grantee=grant.grantee, right=right),
    )


def plan_send_rights(
    account: api.Account,
    current: list[api.SendGrant],
    *,
    grant_to: str = "",
    rights: tuple[str, ...] = (),
    revoke: tuple[api.SendGrant, ...] = (),
) -> Plan:
    """Grant ``rights`` to ``grant_to`` and/or revoke the given grants, compared with the
    grants on the server (``current``, read just before)."""
    plan = Plan(title=t("plan.rights.title", name=account.name), account=account.name)
    if grant_to:
        grantee = api.validate_email(grant_to, "delegate")
        if grantee.lower() in account.addresses:
            raise ValueError(t("plan.err.own_delegate"))
        if not rights:
            raise ValueError(t("plan.err.no_right"))
        for right in rights:
            held = any(
                g.grantee.lower() == grantee.lower() and g.right == right and not g.deny
                for g in current
            )
            if held:
                plan.notes.append(t("plan.right.held", grantee=grantee, right=_right(right)))
            else:
                plan.steps.append(_grant_step(account.name, grantee, right))
    for grant in revoke:
        if grant in current:
            plan.steps.append(_revoke_step(account.name, grant))
        else:
            plan.notes.append(
                t("plan.right.gone", grantee=grant.grantee, right=_right(grant.right))
            )
    if not plan.steps and not plan.notes:
        plan.notes.append(t("plan.nothing"))
    return plan
