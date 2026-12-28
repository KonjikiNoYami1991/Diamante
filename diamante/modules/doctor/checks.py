"""Doctor results as monitoring checks (``diamante check doctor|cert|dns``).

Same contract as the health checks: exit 0 OK, 1 WARNING, 2 CRITICAL, 3 UNKNOWN and an
English one-line summary (monitoring tools parse it).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from diamante.core.i18n import tr
from diamante.core.profiles import Profile
from diamante.modules.doctor.model import DoctorReport, Severity
from diamante.modules.doctor.runner import run_doctor
from diamante.modules.health.checks import CheckResult, Perf, Status, unknown

DOCTOR_CHECKS = {"doctor": ("directory", "access"), "cert": ("cert",), "dns": ("dns",)}


def to_result(check: str, report: DoctorReport, perf: list[Perf] | None = None) -> CheckResult:
    worst = report.worst
    status = {
        Severity.CRITICAL: Status.CRITICAL,
        Severity.WARNING: Status.WARNING,
    }.get(worst, Status.OK)
    problems = report.problems()
    if problems:
        by_check = Counter(f.check for f in problems)
        crit, warn = report.count(Severity.CRITICAL), report.count(Severity.WARNING)
        summary = tr("{crit} critical, {warn} warning: ", crit=crit, warn=warn) + ", ".join(
            f"{name} {n}" for name, n in sorted(by_check.items())
        )
        first = max(problems, key=lambda f: f.severity)
        summary += tr(" (e.g. {subject})", subject=first.subject)
    else:
        summary = tr(
            "no problem found ({count} item(s) checked or noted)", count=len(report.findings)
        )
    if report.errors:
        if status is Status.OK:
            status = Status.UNKNOWN
        summary += tr("; not checked: ") + "; ".join(report.errors)
    details: dict[str, Any] = {
        "findings": [f.as_dict() for f in report.sorted()],
        "errors": report.errors,
        "notes": report.notes,
    }
    if report.dns_source:
        details["dns"] = {"source": report.dns_source, "servers": list(report.dns_servers)}
    perfdata = perf or [
        Perf("critical", report.count(Severity.CRITICAL)),
        Perf("warning", report.count(Severity.WARNING)),
    ]
    return CheckResult(check, status, summary, perfdata, details)


def run_doctor_check(
    check: str,
    profile: Profile,
    password_provider: Callable[[], str],
    *,
    warn: float | None = None,
    crit: float | None = None,
    domains: list[str] | None = None,
    **kw: Any,
) -> CheckResult:
    """``cert``: --warn/--crit are days left (defaults from the profile)."""
    if check not in DOCTOR_CHECKS:
        return unknown(check, tr("unknown check '{check}'", check=check))
    if check == "cert" and (warn is not None or crit is not None):
        th = profile.thresholds
        try:
            new = th.model_copy(
                update={
                    "cert_warn_days": int(warn if warn is not None else th.cert_warn_days),
                    "cert_crit_days": int(crit if crit is not None else th.cert_crit_days),
                }
            )
            type(th).model_validate(new.model_dump())
        except ValueError as exc:
            return unknown(check, str(exc))
        profile = profile.model_copy(update={"thresholds": new})
    try:
        report = run_doctor(
            profile, password_provider, sections=DOCTOR_CHECKS[check], domains=domains, **kw
        )
    except ValueError as exc:
        return unknown(check, str(exc))
    perf = None
    if check == "cert":
        th = profile.thresholds
        perf = [
            Perf(
                f"days_{f.subject.rsplit(':', 1)[-1]}",
                f.params["days"],
                th.cert_warn_days,
                th.cert_crit_days,
            )
            for f in report.findings
            if f.check == "cert_expiry"
        ]
    return to_result(check, report, perf)
