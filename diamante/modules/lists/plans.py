"""Distribution list changes as plans (same flow as account plans: built from the list's
current state with read-only calls, confirmed step by step, run or dry-run through
``diamante.core.writes.execute`` with write mode and the audit log)."""

from __future__ import annotations

from diamante.core.writes import PlannedChange
from diamante.modules.accounts import api as accounts_api
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.lists import api
from diamante.modules.lists.api import DistList

SHOWN_LINES = 25


def _lines(values: list[str]) -> tuple[str, ...]:
    """At most SHOWN_LINES values in the confirmation (the audit log keeps them all)."""
    shown = list(values[:SHOWN_LINES])
    if len(values) > SHOWN_LINES:
        shown.append(f"… and {len(values) - SHOWN_LINES} more")
    return tuple(shown)


def _chunks(values: list[str], size: int = api.MEMBERS_PER_REQUEST) -> list[list[str]]:
    return [values[i : i + size] for i in range(0, len(values), size)]


def plan_create(name: str, attrs: dict[str, accounts_api.AttrValue]) -> Plan:
    name = accounts_api.validate_email(name, "list")
    api.attr_elements(attrs)  # refuses anything that is not a list property
    plan = Plan(title=f"New distribution list {name}", account=name)
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.create",
                name,
                f"create distribution list {name}",
                tuple(f"{k}: {v}" for k, v in attrs.items()),
                {"attrs": dict(attrs)},
            ),
            run=lambda c: api.create_list(c, name, attrs),
            rollback=f"delete list {name}",
        )
    )
    return plan


def plan_delete(dl: DistList) -> Plan:
    plan = Plan(title=f"Delete distribution list {dl.name}", account=dl.name)
    lines = [f"{len(dl.members)} members, {len(dl.aliases)} aliases"]
    lines += [f"member: {m}" for m in _lines(dl.members)]
    lines += [f"alias: {a}" for a in dl.aliases]
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.delete",
                dl.name,
                f"delete distribution list {dl.name}",
                tuple(lines),
                {
                    "dl_id": dl.id,
                    "members": list(dl.members),
                    "aliases": dl.aliases,
                    "owners": [o.name for o in dl.owners],
                },
            ),
            run=lambda c: api.delete_list(c, dl.id),
            rollback=(
                f"cannot be undone: create {dl.name} again and add its members and aliases "
                "(all listed in the audit log)"
            ),
        )
    )
    if dl.owners:
        plan.notes.append("owners: " + ", ".join(o.name for o in dl.owners))
    return plan


def plan_members(dl: DistList, add: list[str], remove: list[str]) -> Plan:
    """Add / remove members (one request per MEMBERS_PER_REQUEST addresses)."""
    if dl.dynamic:
        raise ValueError(f"{dl.name} is a dynamic list: its members are not edited here.")
    plan = Plan(title=f"Members of {dl.name}", account=dl.name)
    to_add = []
    for address in dict.fromkeys(accounts_api.validate_email(a, "member") for a in add):
        if dl.is_member(address):
            plan.notes.append(f"already a member: {address}")
        elif address.lower() == dl.name.lower():
            plan.notes.append(f"a list cannot contain itself: {address}")
        else:
            to_add.append(address)
    present = {m.lower(): m for m in dl.members}
    to_remove = []
    for address in dict.fromkeys(a.strip() for a in remove if a.strip()):
        if address.lower() in present:
            to_remove.append(present[address.lower()])
        else:
            plan.notes.append(f"not a member: {address}")
    for chunk in _chunks(to_add):
        plan.steps.append(
            Step(
                PlannedChange(
                    "dl.members.add",
                    dl.name,
                    f"add {len(chunk)} member(s) to {dl.name}",
                    _lines(chunk),
                    {"dl_id": dl.id, "members": chunk},
                ),
                run=lambda c, chunk=chunk: accounts_api.add_dl_members(c, dl.id, chunk),
                rollback=f"remove them from {dl.name}",
            )
        )
    for chunk in _chunks(to_remove):
        plan.steps.append(
            Step(
                PlannedChange(
                    "dl.members.remove",
                    dl.name,
                    f"remove {len(chunk)} member(s) from {dl.name}",
                    _lines(chunk),
                    {"dl_id": dl.id, "members": chunk},
                ),
                run=lambda c, chunk=chunk: accounts_api.remove_dl_members(c, dl.id, chunk),
                rollback=f"add them to {dl.name} again",
            )
        )
    return plan


def plan_aliases(dl: DistList, add: list[str], remove: list[str]) -> Plan:
    plan = Plan(title=f"Aliases of {dl.name}", account=dl.name)
    current = {a.lower(): a for a in dl.aliases}
    for alias in dict.fromkeys(accounts_api.validate_email(a, "alias") for a in add):
        if alias.lower() in current or alias.lower() == dl.name.lower():
            plan.notes.append(f"already an address of the list: {alias}")
            continue
        plan.steps.append(
            Step(
                PlannedChange(
                    "dl.alias.add",
                    dl.name,
                    f"add alias {alias}",
                    (alias,),
                    {"dl_id": dl.id, "alias": alias},
                ),
                run=lambda c, a=alias: api.add_alias(c, dl.id, a),
                rollback=f"remove alias {alias}",
            )
        )
    for alias in dict.fromkeys(a.strip() for a in remove if a.strip()):
        if alias.lower() not in current:
            plan.notes.append(f"not an alias of the list: {alias}")
            continue
        alias = current[alias.lower()]
        plan.steps.append(
            Step(
                PlannedChange(
                    "dl.alias.remove",
                    dl.name,
                    f"remove alias {alias}",
                    (alias,),
                    {"dl_id": dl.id, "alias": alias},
                ),
                run=lambda c, a=alias: api.remove_alias(c, dl.id, a),
                rollback=f"add alias {alias} again",
            )
        )
    return plan


def plan_properties(dl: DistList, wanted: dict[str, str]) -> Plan:
    """Only the properties whose value really changes; "" removes the attribute."""
    plan = Plan(title=f"Properties of {dl.name}", account=dl.name)
    changes: dict[str, accounts_api.AttrValue] = {}
    lines = []
    for name, value in wanted.items():
        if name not in api.PROPERTY_KIND:
            raise ValueError(f"Not an editable list property: {name}")
        value = value.strip()
        if api.PROPERTY_KIND[name] == "email" and value:
            accounts_api.validate_email(value, name)
        old = ", ".join(dl.attrs.get(name, []))
        if value == old:
            continue
        changes[name] = value
        lines.append(f"{name}: {old or '(empty)'} → {value or '(removed)'}")
    if not changes:
        plan.notes.append("no property changed")
        return plan
    plan.steps.append(
        Step(
            PlannedChange(
                "dl.modify",
                dl.name,
                f"change {len(changes)} propert{'y' if len(changes) == 1 else 'ies'} of {dl.name}",
                tuple(lines),
                {"dl_id": dl.id, "attrs": dict(changes)},
            ),
            run=lambda c: api.modify_list(c, dl.id, changes),
            rollback="set the old values again: "
            + "; ".join(f"{n} = {', '.join(dl.attrs.get(n, [])) or '(empty)'}" for n in changes),
        )
    )
    return plan
