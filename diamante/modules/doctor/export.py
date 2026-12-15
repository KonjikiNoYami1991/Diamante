"""Doctor report -> XLSX / PDF through the audit report writers."""

from __future__ import annotations

from diamante.modules.audit_reports.model import Column, Report, Table
from diamante.modules.doctor.model import DoctorReport

COLUMNS = [
    Column("severity", "doc.col.severity", width=12),
    Column("section", "doc.col.section", width=14),
    Column("check", "doc.col.check", width=26),
    Column("subject", "doc.col.subject", width=34),
    Column("detail", "doc.col.detail", width=60),
    Column("why", "doc.col.why", width=60),
]


def to_report(doctor: DoctorReport, *, host: str, profile_name: str) -> Report:
    from diamante.core.i18n import t

    rows = [
        {
            "severity": f.severity.label,
            "section": t(f"doc.section.{f.section}"),
            "check": t(f"doc.check.{f.check}"),
            "subject": f.subject,
            "detail": f.detail,
            "why": f.explanation,
        }
        for f in doctor.sorted()
    ]
    notes = doctor.note_texts() + [t("doc.not_checked", detail=e) for e in doctor.errors]
    return Report(
        report_id="doctor",
        title_key="doc.title",
        profile_name=profile_name,
        host=host,
        params={
            "doctor_sections": ", ".join(t(f"doc.section.{s}") for s in doctor.sections),
            "doctor_problems": len(doctor.problems()),
        },
        notes=notes,
        tables=[Table("doc.table", COLUMNS, rows)],
    )
