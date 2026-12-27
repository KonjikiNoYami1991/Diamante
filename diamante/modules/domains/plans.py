"""Plans that change a domain's settings or a class of service's policies (ModifyDomain,
ModifyCos): only the values that really change, shown in words, with the old values
as the way back. Same confirmation, dry run and audit as every other plan."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from diamante.core.attrcat import Attr
from diamante.core.i18n import t
from diamante.core.writes import PlannedChange
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.domains import api
from diamante.modules.domains.text import value_text

Wanted = Mapping[str, list[str]]


def _changes(before: Mapping[str, list[str]], wanted: Wanted) -> dict[str, list[str]]:
    return {
        k: [v for v in values if v != ""]
        for k, values in wanted.items()
        if [v for v in values if v != ""] != list(before.get(k, []))
    }


def _plan(
    *,
    title: str,
    target: str,
    action: str,
    summary: str,
    before: Mapping[str, list[str]],
    wanted: Wanted,
    label: Callable[[str], str],
    show: Callable[[str, list[str]], str],
    run: Callable[[object, dict[str, list[str]]], None],
) -> Plan:
    plan = Plan(title=title, account=target)
    changes = _changes(before, wanted)
    if not changes:
        plan.notes.append(t("plan.already_set"))
        return plan
    lines = tuple(
        f"{label(k)}: {show(k, list(before.get(k, [])))} → {show(k, v)}" for k, v in changes.items()
    )
    restore = "; ".join(f"{label(k)} = {show(k, list(before.get(k, [])))}" for k in changes)
    plan.steps.append(
        Step(
            change=PlannedChange(
                action=action,
                target=target,
                summary=summary,
                lines=lines,
                details={"attrs": changes, "previous": {k: before.get(k, []) for k in changes}},
            ),
            run=lambda c: run(c, changes),
            rollback=t("plan.restore", values=restore),
        )
    )
    return plan


def plan_domain(domain: api.Domain, wanted: Wanted, cos_names: Mapping[str, str]) -> Plan:
    def show(attr: str, values: list[str]) -> str:
        if not values:
            return t("plan.empty")
        if attr == "zimbraDomainDefaultCOSId":
            return ", ".join(cos_names.get(v, v) for v in values)
        if attr == "zimbraDomainCOSMaxAccounts":
            parts = (v.rpartition(":") for v in values)
            return ", ".join(f"{cos_names.get(c, c)}: {n}" for c, _s, n in parts)
        return ", ".join(value_text(attr, v) for v in values)

    return _plan(
        title=t("dmp.title", name=domain.name),
        target=domain.name,
        action="domain.modify",
        summary=t("dmp.modify", name=domain.name),
        before=domain.attrs,
        wanted=wanted,
        label=lambda a: t(f"dom.set.{a}"),
        show=show,
        run=lambda c, attrs: api.modify_domain(c, domain.id, attrs),  # type: ignore[arg-type]
    )


def plan_cos(cos: api.Cos, wanted: Wanted, servers: Mapping[str, str]) -> Plan:
    def show(attr: str, values: list[str]) -> str:
        if not values:
            return t("plan.empty")
        return ", ".join(value_text(attr, v, servers) for v in values)

    def label(attr: str) -> str:
        if attr == "zimbraMailHostPool":
            return t("dom.pol.zimbraMailHostPool.named")
        return t(f"dom.pol.{attr}")

    return _plan(
        title=t("cpp.title", name=cos.name),
        target=cos.name,
        action="cos.modify",
        summary=t("cpp.modify", name=cos.name),
        before=cos.attrs,
        wanted=wanted,
        label=label,
        show=show,
        run=lambda c, attrs: api.modify_cos(c, cos.id, attrs),  # type: ignore[arg-type]
    )


def _catalog_plan(
    catalog: tuple[Attr, ...],
    *,
    title: str,
    target: str,
    action: str,
    summary: str,
    before: Mapping[str, list[str]],
    wanted: Wanted,
    run: Callable[[object, dict[str, list[str]]], None],
) -> Plan:
    """A plan for attributes of a catalogue: labels and values in words."""
    attrs = {a.name: a for a in catalog}

    def show(name: str, values: list[str]) -> str:
        if not values:
            return t("plan.empty")
        attr = attrs.get(name)
        return ", ".join(attr.words(v) if attr is not None else v for v in values)

    def label(name: str) -> str:
        attr = attrs.get(name)
        return attr.label if attr is not None else name

    return _plan(
        title=title,
        target=target,
        action=action,
        summary=summary,
        before=before,
        wanted=wanted,
        label=label,
        show=show,
        run=run,
    )


def plan_domain_settings(domain: api.Domain, wanted: Wanted) -> Plan:
    """ "All settings" tab of a domain; removing a value goes back to the global one."""
    return _catalog_plan(
        api.domain_catalog(),
        title=t("dmp.title", name=domain.name),
        target=domain.name,
        action="domain.modify",
        summary=t("dmp.modify", name=domain.name),
        before=domain.attrs,
        wanted=wanted,
        run=lambda c, attrs: api.modify_domain(c, domain.id, attrs),  # type: ignore[arg-type]
    )


def plan_cos_settings(cos: api.Cos, wanted: Wanted) -> Plan:
    """ "All settings" tab of a class of service."""
    return _catalog_plan(
        api.cos_catalog(),
        title=t("cpp.title", name=cos.name),
        target=cos.name,
        action="cos.modify",
        summary=t("cpp.modify", name=cos.name),
        before=cos.attrs,
        wanted=wanted,
        run=lambda c, attrs: api.modify_cos(c, cos.id, attrs),  # type: ignore[arg-type]
    )
