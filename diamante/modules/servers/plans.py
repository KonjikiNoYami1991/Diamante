"""Plans that change the global configuration or a server (ModifyConfig /
ModifyServer): only the values that really change, in words, with the old values as
the way back and the services to restart. Same confirmation, dry run and audit as
every other plan."""

from __future__ import annotations

from collections.abc import Mapping

from diamante.core.i18n import t
from diamante.modules.accounts.plans import Plan
from diamante.modules.domains.plans import _plan
from diamante.modules.servers import api


def _attrs() -> dict[str, object]:
    return {a.name: a for a in api.catalog()}


def _show(name: str, values: list[str]) -> str:
    if not values:
        return t("plan.empty")
    attr = _attrs().get(name)
    return ", ".join(attr.words(v) if attr is not None else v for v in values)  # type: ignore[attr-defined]


def _label(name: str) -> str:
    attr = _attrs().get(name)
    return attr.label if attr is not None else name  # type: ignore[attr-defined]


def _restart_note(plan: Plan, changes: Mapping[str, list[str]]) -> None:
    services = sorted({s for name in changes for s in getattr(_attrs().get(name), "restart", ())})
    if services and plan.steps:
        plan.notes.append(t("srv.restart_note", services=", ".join(services)))


def plan_global(before: Mapping[str, list[str]], wanted: Mapping[str, list[str]]) -> Plan:
    plan = _plan(
        title=t("srv.plan.global_title"),
        target=t("srv.global"),
        action="config.modify",
        summary=t("srv.plan.global"),
        before=before,
        wanted=wanted,
        label=_label,
        show=_show,
        run=lambda c, attrs: api.modify_config(c, attrs),  # type: ignore[arg-type]
    )
    _restart_note(plan, wanted)
    return plan


def plan_server(
    server: api.Server, before: Mapping[str, list[str]], wanted: Mapping[str, list[str]]
) -> Plan:
    plan = _plan(
        title=t("srv.plan.server_title", name=server.name),
        target=server.name,
        action="server.modify",
        summary=t("srv.plan.server", name=server.name),
        before=before,
        wanted=wanted,
        label=_label,
        show=_show,
        run=lambda c, attrs: api.modify_server(c, server.id, attrs),  # type: ignore[arg-type]
    )
    _restart_note(plan, wanted)
    return plan
