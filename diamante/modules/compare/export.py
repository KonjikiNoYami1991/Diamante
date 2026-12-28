"""Turn a :class:`Comparison` into a report (XLSX / PDF through the audit report writers)."""

from __future__ import annotations

from diamante.core.i18n import t
from diamante.modules.audit_reports.model import Column, Report, Table
from diamante.modules.compare.diff import Comparison, display_key, shown_values


def section_title(section_id: str) -> str:
    return f"cmp.section.{section_id}"


def status_text(status: str) -> str:
    return t(f"cmp.status.{status}")


def to_report(
    comparison: Comparison, *, only_differences: bool, host: str, profile_name: str
) -> Report:
    labels = comparison.labels()
    columns = [Column("key", "cmp.col.key", width=34)]
    columns += [Column(f"e{i}", "", width=30, label=label) for i, label in enumerate(labels)]
    columns.append(Column("status", "cmp.col.status", width=16))
    tables = []
    for section in comparison.sections:
        rows = []
        for row in section.rows:
            if only_differences and not row.differs:
                continue
            # The PDF fonts have no check mark: write "yes" for keys without values.
            cells = shown_values(row, present=t("report.yes"))
            item = {"key": display_key(row.key), "status": status_text(row.status)}
            item.update({f"e{i}": cell for i, cell in enumerate(cells)})
            rows.append(item)
        tables.append(Table(section_title(section.id), columns, rows))
    hidden = sum(s.hidden for s in comparison.sections)
    return Report(
        report_id=f"compare-{comparison.kind}",
        title_key=f"cmp.report.{comparison.kind}",
        profile_name=profile_name,
        host=host,
        params={
            "compare_objects": ", ".join(labels),
            "compare_differences": comparison.differences,
            "compare_only_differences": only_differences,
            "compare_hidden": hidden,
        },
        notes=["cmp.report.note"],
        tables=tables,
    )
