"""Plan flow shared by pages that change accounts: build in the background (read-only
calls), confirm every step, run or dry-run in the background, show per-step results."""

from __future__ import annotations

from collections.abc import Callable

from diamante.core.i18n import t, tr
from diamante.core.soap import SoapClient
from diamante.modules.accounts import plans
from diamante.qt import confirm
from diamante.qt.outline import Line, OutlineView
from diamante.qt.page import ModulePage


def result_kind(result: str) -> str:
    """How a step result is marked: done, simulated, or failed / not run."""
    if result == plans.RESULT_OK:
        return "ok"
    if result == plans.RESULT_DRY_RUN:
        return "info"
    return "danger"


def step_lines(results: list[plans.StepResult], indent: str = "") -> list[Line]:
    """One line per step with its result in words (and the undo of a failed step)."""
    lines: list[Line] = []
    for i, r in enumerate(results, start=1):
        lines.append(
            (f"{indent}{i}. {r.summary} - {plans.result_text(r.result)}", result_kind(r.result))
        )
        if r.message:
            lines.append((f"{indent}     {r.message}", "warning"))
        if r.result not in ("ok", "dry-run") and r.rollback:
            lines.append((f"{indent}     {t('plan.undo')}: {r.rollback}", "muted"))
    return lines


def result_lines(plan: plans.Plan, results: list[plans.StepResult]) -> list[Line]:
    lines: list[Line] = [plan.title, *step_lines(results, "  ")]
    lines += [(f"  {t('plan.note')}: {n}", "info") for n in plan.notes]
    return lines


class PlanRunner:
    """Owned by a page; ``results`` shows what happened."""

    def __init__(self, page: ModulePage, results: OutlineView) -> None:
        self.page = page
        self.results = results

    def build(
        self,
        build: Callable[[SoapClient], plans.Plan],
        *,
        after: Callable[[], None] | None = None,
        reload: Callable[[str], None] | None = None,
        after_first: Callable[[], None] | None = None,
    ) -> None:
        """``after`` runs when every step succeeded, ``after_first`` when the first one
        did (e.g. to show the password of an account just created, even if a later step
        failed)."""
        page = self.page
        if page.busy or page.profile is None:
            return

        def work() -> plans.Plan:
            try:
                return build(page.client())
            except ValueError:
                raise
            except Exception:
                page.drop_client()
                raise

        page.start(
            work,
            lambda plan: self.confirm_and_run(
                plan, after=after, reload=reload, after_first=after_first
            ),
            text=t("account.planning"),
            failed_key="queue.error",
        )

    def confirm_and_run(
        self,
        plan: plans.Plan,
        *,
        after: Callable[[], None] | None = None,
        reload: Callable[[str], None] | None = None,
        after_first: Callable[[], None] | None = None,
    ) -> None:
        page = self.page
        if not plan.steps:
            self.results.set_lines([plan.title, *(f"  {n}" for n in plan.notes)])
            page.status.set("info", t("account.nothing_to_do"))
            return
        profile = page.profile
        if profile is None:
            return
        dry_run = page.is_dry_run()
        if not confirm.ask_confirmation(page, plan.as_change(), dry_run=dry_run):
            return

        def work() -> list[plans.StepResult]:
            try:
                client = None if dry_run else page.client()
                return plans.run_plan(client, profile, plan, dry_run=dry_run)
            except Exception:
                page.drop_client()
                raise

        def done(results: list[plans.StepResult]) -> None:
            self.results.set_lines(result_lines(plan, results))
            ok = plans.plan_succeeded(results)
            if ok:
                page.status.set("ok", t("account.done"))
            else:
                page.status.set("danger", t("account.partial_failure"))
            page.log(
                f"[{profile.name}] {plan.title}: "
                f"{'ok' if ok else 'failed'}{tr(' (dry run)') if dry_run else ''}"
            )
            first_ok = bool(results) and results[0].result == "ok"
            if first_ok and not dry_run and after_first is not None:
                after_first()
            if ok and not dry_run and after is not None:
                after()
            if not dry_run and reload is not None and plan.account and "@" in plan.account:
                reload(plan.account)

        page.start(work, done, text=t("qt.working"), failed_key="queue.error")
