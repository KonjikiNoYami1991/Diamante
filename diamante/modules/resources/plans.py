"""Calendar resource changes as plans (same flow as account and list plans: built from
the resource as it is now on the server, confirmed step by step, run or dry-run through
``diamante.core.writes.execute`` with write mode and the audit log)."""

from __future__ import annotations

from diamante.core.writes import PlannedChange
from diamante.modules.accounts.api import AttrValue, validate_email
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.resources import api
from diamante.modules.resources.api import Resource


def plan_create(name: str, res_type: str, display_name: str, attrs: dict[str, str]) -> Plan:
    """A new resource: ``displayName`` and ``zimbraCalResType`` are required."""
    name = validate_email(name, "resource")
    if res_type not in api.TYPES:
        raise ValueError(f"Type: {' or '.join(api.TYPES)}")
    if not display_name.strip():
        raise ValueError("A display name is required.")
    values: dict[str, AttrValue] = {api.TYPE_ATTR: res_type, "displayName": display_name.strip()}
    for key, value in attrs.items():
        value = api.check_value(key, value)
        if value:
            values[key] = value
    api.attr_elements(values, creating=True)
    plan = Plan(title=f"New resource {name}", account=name)
    plan.steps.append(
        Step(
            PlannedChange(
                "resource.create",
                name,
                f"create resource {name} ({res_type})",
                tuple(f"{k}: {v}" for k, v in values.items()),
                {"attrs": dict(values)},
            ),
            run=lambda c: api.create_resource(c, name, values),
            rollback=f"delete resource {name}",
        )
    )
    return plan


def plan_properties(resource: Resource, wanted: dict[str, str]) -> Plan:
    """Only the properties whose value really changes; "" removes the attribute."""
    plan = Plan(title=f"Properties of {resource.name}", account=resource.name)
    changes: dict[str, AttrValue] = {}
    lines = []
    for name, value in wanted.items():
        value = api.check_value(name, value)
        old = ", ".join(resource.attrs.get(name, []))
        if value == old:
            continue
        if name == "displayName" and not value:
            raise ValueError("A resource needs a display name.")
        changes[name] = value
        lines.append(f"{name}: {old or '(empty)'} → {value or '(removed)'}")
    if not changes:
        plan.notes.append("no property changed")
        return plan
    count = len(changes)
    plan.steps.append(
        Step(
            PlannedChange(
                "resource.modify",
                resource.name,
                f"change {count} propert{'y' if count == 1 else 'ies'} of {resource.name}",
                tuple(lines),
                {"resource_id": resource.id, "attrs": dict(changes)},
            ),
            run=lambda c: api.modify_resource(c, resource.id, changes),
            rollback="set the old values again: "
            + "; ".join(
                f"{n} = {', '.join(resource.attrs.get(n, [])) or '(empty)'}" for n in changes
            ),
        )
    )
    return plan


def plan_delete(resource: Resource) -> Plan:
    plan = Plan(title=f"Delete resource {resource.name}", account=resource.name)
    kept = {
        k: v
        for k, v in resource.attrs.items()
        if k in api.PROPERTY_KIND or k in (api.TYPE_ATTR, "zimbraMailAlias")
    }
    lines = [f"{k}: {', '.join(v)}" for k, v in sorted(kept.items())]
    plan.steps.append(
        Step(
            PlannedChange(
                "resource.delete",
                resource.name,
                f"delete resource {resource.name} and its calendar",
                tuple(lines),
                {"resource_id": resource.id, "attrs": kept},
            ),
            run=lambda c: api.delete_resource(c, resource.id),
            rollback=(
                f"cannot be undone: create {resource.name} again with these properties "
                "(all in the audit log); its bookings are lost"
            ),
        )
    )
    return plan
