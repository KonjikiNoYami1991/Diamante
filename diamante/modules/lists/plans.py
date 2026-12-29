"""Distribution list changes as plans (same flow as account plans: built from the list's
current state with read-only calls, confirmed step by step, run or dry-run through
``diamante.core.writes.execute`` with write mode and the audit log)."""

from __future__ import annotations

from diamante.core.i18n import t, tr
from diamante.core.soap import SoapClient
from diamante.core.writes import PlannedChange
from diamante.modules.accounts import api as accounts_api
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.accounts.text import boolean
from diamante.modules.lists import api
from diamante.modules.lists.api import DistList

SHOWN_LINES = 25


def _lines(values: list[str]) -> tuple[str, ...]:
    """At most SHOWN_LINES values in the confirmation (the audit log keeps them all)."""
    shown = list(values[:SHOWN_LINES])
    if len(values) > SHOWN_LINES:
        shown.append(t("plan.more", n=len(values) - SHOWN_LINES))
    return tuple(shown)


def _prop(name: str) -> str:
    return t(f"dl.prop.{name}")


def _value(name: str, value: str) -> str:
    """A list property value in words (booleans as Yes/No)."""
    return boolean(value) if api.PROPERTY_KIND.get(name) == "bool" else value


def _chunks(values: list[str], size: int = api.MEMBERS_PER_REQUEST) -> list[list[str]]:
    return [values[i : i + size] for i in range(0, len(values), size)]


def plan_create(name: str, attrs: dict[str, accounts_api.AttrValue]) -> Plan:
    name = accounts_api.validate_email(name, "list")
    api.attr_elements(attrs)  # refuses anything that is not a list property
    plan = Plan(title=t("dlp.create.title", name=name), account=name)
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.create",
                name,
                t("dlp.create", name=name),
                tuple(f"{_prop(k)}: {_value(k, str(v))}" for k, v in attrs.items()),
                {"attrs": dict(attrs)},
            ),
            run=lambda c: api.create_list(c, name, attrs),
            rollback=t("dlp.create.undo", name=name),
        )
    )
    return plan


def plan_create_dynamic(name: str, url: str, attrs: dict[str, accounts_api.AttrValue]) -> Plan:
    """A dynamic list: its members are whoever its rule (an LDAP query) finds."""
    name = accounts_api.validate_email(name, "list")
    url = api.validate_member_url(url)
    api.attr_elements(attrs)
    plan = Plan(title=t("dlp.create.title", name=name), account=name)
    lines = [t("dlp.dynamic.rule", url=url)]
    lines += [f"{_prop(k)}: {_value(k, str(v))}" for k, v in attrs.items()]
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.create_dynamic",
                name,
                t("dlp.dynamic", name=name),
                tuple(lines),
                {"attrs": dict(attrs), "memberURL": url},
            ),
            run=lambda c: api.create_dynamic_list(c, name, url, attrs),
            rollback=t("dlp.create.undo", name=name),
        )
    )
    plan.notes.append(t("dlp.dynamic.note"))
    return plan


def plan_duplicate(dl: DistList, new_name: str) -> Plan:
    """A new list like ``dl``: same properties and, for a normal list, same members
    (a dynamic one gets the same rule). Aliases and owners are not copied."""
    attrs: dict[str, accounts_api.AttrValue] = {
        name: value for name, _kind in api.PROPERTY_ATTRS if (value := dl.get(name))
    }
    if dl.dynamic:
        plan = plan_create_dynamic(new_name, api.member_url(dl), attrs)
    else:
        plan = plan_create(new_name, attrs)
        name = plan.account
        for chunk in _chunks(list(dl.members)):

            def add(c: SoapClient, chunk: list[str] = chunk) -> None:
                new = accounts_api.get_distribution_list(c, name)  # its id, just created
                accounts_api.add_dl_members(c, new.id, chunk)

            plan.steps.append(
                Step(
                    PlannedChange(
                        "dl.members.add",
                        name,
                        t("dlp.members.add", n=len(chunk), name=name),
                        _lines(chunk),
                        {"members": chunk, "copied_from": dl.name},
                    ),
                    run=add,
                    rollback=t("dlp.members.add.undo", name=name),
                )
            )
    plan.title = t("dlp.duplicate.title", name=plan.account, source=dl.name)
    plan.notes.append(t("dlp.duplicate.note"))
    return plan


def plan_member_url(dl: DistList, url: str) -> Plan:
    """A new rule for a dynamic list (ModifyDistributionList, ``memberURL``)."""
    if not dl.dynamic:
        raise ValueError(t("dlp.err.static", name=dl.name))
    url = api.validate_member_url(url)
    old = api.member_url(dl)
    plan = Plan(title=t("dlp.rule.title", name=dl.name), account=dl.name)
    if url == old:
        plan.notes.append(t("plan.already_set"))
        return plan
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.member_url",
                dl.name,
                t("dlp.rule", name=dl.name),
                (f"{old or t('plan.empty')} → {url}",),
                {"dl_id": dl.id, "old": old, "new": url},
            ),
            run=lambda c: api.set_member_url(c, dl.id, url),
            rollback=t("dlp.rule.undo", url=old or t("plan.empty")),
        )
    )
    plan.notes.append(t("dlp.dynamic.note"))
    return plan


def plan_rename(dl: DistList, new_name: str) -> Plan:
    """A new address (RenameDistributionList); the old one is not kept as an alias."""
    new_name = accounts_api.validate_email(new_name.strip().lower(), "list")
    plan = Plan(title=t("plan.rename.title", name=dl.name), account=new_name)
    if new_name == dl.name.lower():
        plan.notes.append(t("plan.already_set"))
        return plan
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.rename",
                dl.name,
                t("plan.rename", name=dl.name, new=new_name),
                (t("plan.rename.line", old=dl.name, new=new_name),),
                {"id": dl.id, "old": dl.name, "new": new_name},
            ),
            run=lambda c: api.rename_list(c, dl.id, new_name),
            rollback=t("plan.rename.undo", new=new_name, old=dl.name),
        )
    )
    plan.notes.append(t("plan.rename.note", old=dl.name))
    return plan


def plan_delete(dl: DistList) -> Plan:
    plan = Plan(title=t("dlp.delete.title", name=dl.name), account=dl.name)
    lines = [t("dlp.delete.count", members=len(dl.members), aliases=len(dl.aliases))]
    lines += [f"{t('dlp.member')}: {m}" for m in _lines(dl.members)]
    lines += [f"{t('dlp.alias')}: {a}" for a in dl.aliases]
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.delete",
                dl.name,
                t("dlp.delete", name=dl.name),
                tuple(lines),
                {
                    "dl_id": dl.id,
                    "members": list(dl.members),
                    "aliases": dl.aliases,
                    "owners": [o.name for o in dl.owners],
                },
            ),
            run=lambda c: api.delete_list(c, dl.id),
            rollback=t("dlp.delete.undo", name=dl.name),
        )
    )
    if dl.owners:
        plan.notes.append(t("dlp.owners", owners=", ".join(o.name for o in dl.owners)))
    return plan


def plan_members(dl: DistList, add: list[str], remove: list[str]) -> Plan:
    """Add / remove members (one request per MEMBERS_PER_REQUEST addresses)."""
    if dl.dynamic:
        raise ValueError(t("dlp.err.dynamic", name=dl.name))
    plan = Plan(title=t("dlp.members.title", name=dl.name), account=dl.name)
    to_add = []
    for address in dict.fromkeys(accounts_api.validate_email(a, "member") for a in add):
        if dl.is_member(address):
            plan.notes.append(t("dlp.already_member", address=address))
        elif address.lower() == dl.name.lower():
            plan.notes.append(t("dlp.itself", address=address))
        else:
            to_add.append(address)
    present = {m.lower(): m for m in dl.members}
    to_remove = []
    for address in dict.fromkeys(a.strip() for a in remove if a.strip()):
        if address.lower() in present:
            to_remove.append(present[address.lower()])
        else:
            plan.notes.append(t("dlp.not_member", address=address))
    for chunk in _chunks(to_add):
        plan.steps.append(
            Step(
                PlannedChange(
                    "dl.members.add",
                    dl.name,
                    t("dlp.members.add", n=len(chunk), name=dl.name),
                    _lines(chunk),
                    {"dl_id": dl.id, "members": chunk},
                ),
                run=lambda c, chunk=chunk: accounts_api.add_dl_members(c, dl.id, chunk),
                rollback=t("dlp.members.add.undo", name=dl.name),
            )
        )
    for chunk in _chunks(to_remove):
        plan.steps.append(
            Step(
                PlannedChange(
                    "dl.members.remove",
                    dl.name,
                    t("dlp.members.remove", n=len(chunk), name=dl.name),
                    _lines(chunk),
                    {"dl_id": dl.id, "members": chunk},
                ),
                run=lambda c, chunk=chunk: accounts_api.remove_dl_members(c, dl.id, chunk),
                rollback=t("dlp.members.remove.undo", name=dl.name),
            )
        )
    return plan


def plan_aliases(dl: DistList, add: list[str], remove: list[str]) -> Plan:
    plan = Plan(title=t("plan.aliases.title", name=dl.name), account=dl.name)
    current = {a.lower(): a for a in dl.aliases}
    for alias in dict.fromkeys(accounts_api.validate_email(a, "alias") for a in add):
        if alias.lower() in current or alias.lower() == dl.name.lower():
            plan.notes.append(t("dlp.alias.already", alias=alias))
            continue
        plan.steps.append(
            Step(
                PlannedChange(
                    "dl.alias.add",
                    dl.name,
                    t("plan.alias.add", alias=alias),
                    (alias,),
                    {"dl_id": dl.id, "alias": alias},
                ),
                run=lambda c, a=alias: api.add_alias(c, dl.id, a),
                rollback=t("plan.alias.remove", alias=alias),
            )
        )
    for alias in dict.fromkeys(a.strip() for a in remove if a.strip()):
        if alias.lower() not in current:
            plan.notes.append(t("dlp.alias.not", alias=alias))
            continue
        alias = current[alias.lower()]
        plan.steps.append(
            Step(
                PlannedChange(
                    "dl.alias.remove",
                    dl.name,
                    t("plan.alias.remove", alias=alias),
                    (alias,),
                    {"dl_id": dl.id, "alias": alias},
                ),
                run=lambda c, a=alias: api.remove_alias(c, dl.id, a),
                rollback=t("plan.alias.again", alias=alias),
            )
        )
    return plan


def plan_properties(dl: DistList, wanted: dict[str, str]) -> Plan:
    """Only the properties whose value really changes; "" removes the attribute."""
    plan = Plan(title=t("dlp.props.title", name=dl.name), account=dl.name)
    changes: dict[str, accounts_api.AttrValue] = {}
    lines = []
    for name, value in wanted.items():
        if name not in api.PROPERTY_KIND:
            raise ValueError(tr("Not an editable list property: {name}", name=name))
        value = value.strip()
        if api.PROPERTY_KIND[name] == "email" and value:
            accounts_api.validate_email(value, name)
        old = ", ".join(dl.attrs.get(name, []))
        if value == old:
            continue
        changes[name] = value
        before = _value(name, old) if old else t("plan.empty")
        after = _value(name, value) if value else t("plan.removed")
        lines.append(f"{_prop(name)}: {before} → {after}")
    if not changes:
        plan.notes.append(t("plan.no_property"))
        return plan
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.modify",
                dl.name,
                t("plan.props", n=len(changes), name=dl.name),
                tuple(lines),
                {"dl_id": dl.id, "attrs": dict(changes)},
            ),
            run=lambda c: api.modify_list(c, dl.id, changes),
            rollback=t(
                "plan.restore",
                values="; ".join(
                    f"{_prop(n)} = {_value(n, ', '.join(dl.attrs.get(n, []))) or t('plan.empty')}"
                    for n in changes
                ),
            ),
        )
    )
    return plan
