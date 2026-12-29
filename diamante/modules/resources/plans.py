"""Calendar resource changes as plans (same flow as account and list plans: built from
the resource as it is now on the server, confirmed step by step, run or dry-run through
``diamante.core.writes.execute`` with write mode and the audit log)."""

from __future__ import annotations

from diamante.core.i18n import t
from diamante.core.writes import PlannedChange
from diamante.modules.accounts.api import AttrValue, validate_email
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.accounts.text import boolean
from diamante.modules.resources import api
from diamante.modules.resources.api import Resource


def _prop(name: str) -> str:
    if name == api.TYPE_ATTR:
        return t("rsp.type")
    if name == "zimbraMailAlias":
        return t("account.aliases")
    shown = t(f"res.prop.{name}")
    return name if shown.startswith("res.prop.") else shown


def _value(name: str, value: str) -> str:
    """A resource property value in words (Yes/No, the type by name)."""
    if name == api.TYPE_ATTR and value in api.TYPES:
        return t(f"res.type.{value}")
    return boolean(value) if api.PROPERTY_KIND.get(name) == "bool" else value


def plan_create(name: str, res_type: str, display_name: str, attrs: dict[str, str]) -> Plan:
    """A new resource: ``displayName`` and ``zimbraCalResType`` are required."""
    name = validate_email(name, "resource")
    if res_type not in api.TYPES:
        raise ValueError(t("rsp.err.type", types=" / ".join(t(f"res.type.{x}") for x in api.TYPES)))
    if not display_name.strip():
        raise ValueError(t("rsp.err.display_name"))
    values: dict[str, AttrValue] = {api.TYPE_ATTR: res_type, "displayName": display_name.strip()}
    for key, value in attrs.items():
        value = api.check_value(key, value)
        if value:
            values[key] = value
    api.attr_elements(values, creating=True)
    plan = Plan(title=t("rsp.create.title", name=name), account=name)
    plan.steps.append(
        Step(
            PlannedChange(
                "resource.create",
                name,
                t("rsp.create", name=name, type=_value(api.TYPE_ATTR, res_type)),
                tuple(f"{_prop(k)}: {_value(k, str(v))}" for k, v in values.items()),
                {"attrs": dict(values)},
            ),
            run=lambda c: api.create_resource(c, name, values),
            rollback=t("rsp.create.undo", name=name),
        )
    )
    return plan


def plan_duplicate(resource: Resource, new_name: str, display_name: str) -> Plan:
    """A new resource like ``resource``: same type and same properties (booking
    rules, place, contact), with its own address and name."""
    attrs = {
        name: value
        for name, _kind, _tab in api.PROPERTY_ATTRS
        if name != "displayName" and (value := resource.get(name))
    }
    plan = plan_create(new_name, resource.type, display_name, attrs)
    plan.title = t("rsp.duplicate.title", name=plan.account, source=resource.name)
    return plan


def plan_properties(resource: Resource, wanted: dict[str, str]) -> Plan:
    """Only the properties whose value really changes; "" removes the attribute."""
    plan = Plan(title=t("dlp.props.title", name=resource.name), account=resource.name)
    changes: dict[str, AttrValue] = {}
    lines = []
    for name, value in wanted.items():
        value = api.check_value(name, value)
        old = ", ".join(resource.attrs.get(name, []))
        if value == old:
            continue
        if name == "displayName" and not value:
            raise ValueError(t("rsp.err.display_name"))
        changes[name] = value
        before = _value(name, old) if old else t("plan.empty")
        after = _value(name, value) if value else t("plan.removed")
        lines.append(f"{_prop(name)}: {before} → {after}")
    if not changes:
        plan.notes.append(t("plan.no_property"))
        return plan
    count = len(changes)
    plan.steps.append(
        Step(
            PlannedChange(
                "resource.modify",
                resource.name,
                t("plan.props", n=count, name=resource.name),
                tuple(lines),
                {"resource_id": resource.id, "attrs": dict(changes)},
            ),
            run=lambda c: api.modify_resource(c, resource.id, changes),
            rollback=t(
                "plan.restore",
                values="; ".join(
                    f"{_prop(n)} = "
                    f"{_value(n, ', '.join(resource.attrs.get(n, []))) or t('plan.empty')}"
                    for n in changes
                ),
            ),
        )
    )
    return plan


def plan_rename(resource: Resource, new_name: str) -> Plan:
    """A new address (RenameCalendarResource); the old one is not kept as an alias."""
    new_name = validate_email(new_name.strip().lower(), "resource")
    plan = Plan(title=t("plan.rename.title", name=resource.name), account=new_name)
    if new_name == resource.name.lower():
        plan.notes.append(t("plan.already_set"))
        return plan
    plan.steps.append(
        Step(
            PlannedChange(
                "resource.rename",
                resource.name,
                t("plan.rename", name=resource.name, new=new_name),
                (t("plan.rename.line", old=resource.name, new=new_name),),
                {"id": resource.id, "old": resource.name, "new": new_name},
            ),
            run=lambda c: api.rename_resource(c, resource.id, new_name),
            rollback=t("plan.rename.undo", new=new_name, old=resource.name),
        )
    )
    plan.notes.append(t("plan.rename.note", old=resource.name))
    return plan


def plan_delete(resource: Resource) -> Plan:
    plan = Plan(title=t("rsp.delete.title", name=resource.name), account=resource.name)
    kept = {
        k: v
        for k, v in resource.attrs.items()
        if k in api.PROPERTY_KIND or k in (api.TYPE_ATTR, "zimbraMailAlias")
    }
    lines = [f"{_prop(k)}: {', '.join(_value(k, x) for x in v)}" for k, v in sorted(kept.items())]
    plan.steps.append(
        Step(
            PlannedChange(
                "resource.delete",
                resource.name,
                t("rsp.delete", name=resource.name),
                tuple(lines),
                {"resource_id": resource.id, "attrs": kept},
            ),
            run=lambda c: api.delete_resource(c, resource.id),
            rollback=t("rsp.delete.undo", name=resource.name),
        )
    )
    return plan
