"""Clone an account: a new account with the COS, the lists and the attributes of an
existing one (its own values only), on the same profile or on another one.

The plan is built from the source as read by :func:`diamante.modules.bulk.align.read_snapshot`
and shown in full before anything is sent. Never copied: identity and system attributes,
secrets (see :mod:`diamante.modules.bulk.rules`) and aliases (addresses of one person).
"""

from __future__ import annotations

from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.profiles import Profile
from diamante.core.soap import SoapClient
from diamante.core.writes import PlannedChange
from diamante.modules.accounts import api as acc_api
from diamante.modules.accounts.plans import Plan, Step, _label, _show
from diamante.modules.bulk import api
from diamante.modules.bulk.align import COS_ATTR, Snapshot
from diamante.modules.bulk.rules import check_writable, deny_reason


def plan_clone(
    client: SoapClient,
    source: Snapshot,
    new_name: str,
    profile: Profile,
    *,
    password: str | None,
    attrs: list[str] | None = None,
    lists: bool = True,
    own: dict[str, str] | None = None,
) -> Plan:
    """``client``: session on ``profile`` (where the account is created).

    ``attrs``: the attributes to copy (None = every attribute that may be copied);
    ``own``: values of the new account itself (e.g. ``displayName``, ``givenName``)."""
    if source.kind != "account":
        raise ValueError(t("blk.err.clone_kind"))
    new_name = acc_api.validate_email(new_name, "account")
    for name in own or {}:
        check_writable(name)
    plan = Plan(
        title=t("blk.clone.title", source=source.name, profile=source.profile.name, name=new_name),
        account=new_name,
    )
    src = source.sections["attrs"]
    wanted = list(src) if attrs is None else attrs
    copied: dict[str, list[str]] = {}
    skipped: list[str] = []
    for name in wanted:
        if name not in src:
            plan.notes.append(t("blk.not_set", attr=_label(name), name=source.name))
            continue
        reason = deny_reason(name, copying=True)
        if reason is not None or name.lower().endswith("timestamp"):
            skipped.append(name)
            continue
        copied[name] = list(src[name])
    if skipped and attrs is not None:
        plan.notes.append(t("blk.not_copied", attrs=", ".join(sorted(skipped))))
    elif skipped:
        plan.notes.append(t("blk.not_copied_n", n=len(skipped)))
    cos_line = ""
    if COS_ATTR in copied:
        cos_name = copied[COS_ATTR][0] if copied[COS_ATTR] else ""
        cos_ids = {c.name: c.id for c in acc_api.all_cos(client)}
        if cos_name in cos_ids:
            copied[COS_ATTR] = [cos_ids[cos_name]]
            cos_line = f"{_label(COS_ATTR)}: {cos_name}"
        else:
            plan.notes.append(t("blk.cos_default", name=cos_name, profile=profile.name))
            del copied[COS_ATTR]
    api.attr_elements(copied, kind="account", copying=True)  # validate now
    for name, value in (own or {}).items():
        if value.strip():
            copied[name] = [value.strip()]
    lines = [f"{_label(k)}: {_show(v, k)}" for k, v in sorted(copied.items()) if k != COS_ATTR]
    if cos_line:
        lines.insert(0, cos_line)
    lines.append(t("plan.password_set" if password else "plan.password_none"))
    plan.steps.append(
        Step(
            PlannedChange(
                "account.clone",
                new_name,
                t("blk.clone", name=new_name, source=source.name),
                tuple(lines),
                {
                    "source": f"{source.name} ({source.profile.name})",
                    "attrs": copied,
                    "password_set": bool(password),
                },
            ),
            run=lambda c: api.create_account(c, new_name, password, copied, copying=False),
            rollback=t("plan.create.undo", name=new_name),
        )
    )
    if lists:
        for name, via in sorted(source.sections.get("memberships", {}).items()):
            if via:
                continue  # through another list: follows from the direct one
            try:
                dl = acc_api.get_distribution_list(client, name)
            except DiamanteError:
                dl = None
            if dl is None or not dl.id:
                plan.notes.append(t("blk.list_missing", list=name, profile=profile.name))
                continue
            plan.steps.append(
                Step(
                    PlannedChange(
                        "account.dl.add",
                        new_name,
                        t("onp.list_add", address=new_name, list=dl.name),
                        (new_name,),
                        {"dl_id": dl.id, "dl": dl.name},
                    ),
                    run=lambda c, d=dl: acc_api.add_dl_members(c, d.id, [new_name]),
                    rollback=t("plan.dl.undo_add", name=new_name, list=dl.name),
                )
            )
    return plan
