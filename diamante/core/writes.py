"""The single gate every write action goes through (golden rule 4).

A write is described first as a :class:`PlannedChange` (what will change, exactly), shown
to the user for confirmation by the UI, then passed to :func:`execute`, which:

* refuses to send anything when the profile's write mode is off;
* in dry-run mode sends nothing and records the plan;
* otherwise runs the action once and records the outcome (success or error).

Every call, dry run included, appends one entry to the local audit log.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from diamante.core.audit import AuditEntry, AuditLog
from diamante.core.errors import DiamanteError
from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.core.redact import redact

RESULT_OK = "ok"
RESULT_DRY_RUN = "dry-run"


class WriteModeDisabled(DiamanteError):
    """The profile is read-only: enable write mode in the profile first."""


@dataclass(frozen=True)
class PlannedChange:
    action: str  # e.g. "queue.hold"
    target: str  # e.g. "mta1.example.org/deferred"
    summary: str  # one human-readable line
    lines: tuple[str, ...] = ()  # exactly what will change, one line per object
    details: dict[str, Any] = field(default_factory=dict)  # stored in the audit log

    def describe(self, max_lines: int = 50) -> list[str]:
        shown = list(self.lines[:max_lines])
        if len(self.lines) > max_lines:
            shown.append(f"... (+{len(self.lines) - max_lines})")
        return [self.summary, *shown]


def require_write_mode(profile: Profile) -> None:
    if not profile.write_mode_enabled:
        raise WriteModeDisabled(
            tr(
                "Profile '{name}' is read-only: enable write mode in the profile first.",
                name=profile.name,
            )
        )


def execute(
    profile: Profile,
    change: PlannedChange,
    run: Callable[[], Any],
    *,
    dry_run: bool,
    audit: AuditLog | None = None,
) -> str:
    """Run ``run`` for ``change`` under the write-mode rules; return the result label."""
    audit = audit or AuditLog()

    def record(result: str, dry: bool) -> None:
        audit.record(
            AuditEntry(
                action=change.action,
                target=change.target,
                result=result,
                profile=profile.name,
                dry_run=dry,
                details={
                    "server": profile.host,
                    "login": profile.username,
                    "summary": change.summary,
                    "objects": list(change.lines),
                    **change.details,
                },
            )
        )

    if dry_run:
        record(RESULT_DRY_RUN, True)
        return RESULT_DRY_RUN
    require_write_mode(profile)
    try:
        run()
    except DiamanteError as exc:
        record(f"error: {redact(str(exc))}", False)
        raise
    record(RESULT_OK, False)
    return RESULT_OK
