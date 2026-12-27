"""Plans that give or take away global administration. Taking it away is refused,
before any request, from the account Diamante is signed in with and from the last
global administrator: both would lock the administrators out."""

from __future__ import annotations

from collections.abc import Sequence

from diamante.core.i18n import t
from diamante.core.writes import PlannedChange
from diamante.modules.accounts.plans import Plan, Step
from diamante.modules.admins import api


def plan_grant(name: str, account_id: str, admins: Sequence[api.Admin]) -> Plan:
    plan = Plan(title=t("admp.grant.title", name=name), account=name)
    if any(a.id == account_id and a.is_global for a in admins):
        plan.notes.append(t("admp.grant.already", name=name))
        return plan
    plan.steps.append(
        Step(
            change=PlannedChange(
                action="admin.grant",
                target=name,
                summary=t("admp.grant", name=name),
                lines=(t("admp.grant.line"),),
                details={"account_id": account_id},
            ),
            run=lambda c: api.set_global_admin(c, account_id, True),
            rollback=t("admp.grant.undo", name=name),
        )
    )
    return plan


def plan_revoke(admin: api.Admin, admins: Sequence[api.Admin], signed_in: str) -> Plan:
    plan = Plan(title=t("admp.revoke.title", name=admin.name), account=admin.name)
    current = next((a for a in admins if a.id == admin.id), None)
    if current is None or not current.is_global:
        plan.notes.append(t("admp.revoke.not_global", name=admin.name))
    elif admin.name.lower() == signed_in.strip().lower():
        plan.notes.append(t("admp.revoke.yourself"))
    elif sum(a.is_global for a in admins) <= 1:
        plan.notes.append(t("admp.revoke.last"))
    else:
        plan.steps.append(
            Step(
                change=PlannedChange(
                    action="admin.revoke",
                    target=admin.name,
                    summary=t("admp.revoke", name=admin.name),
                    lines=(t("admp.revoke.line"),),
                    details={"account_id": admin.id},
                ),
                run=lambda c: api.set_global_admin(c, admin.id, False),
                rollback=t("admp.revoke.undo", name=admin.name),
            )
        )
    return plan
