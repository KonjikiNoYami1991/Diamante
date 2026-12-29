"""Turn a :class:`Comparison` into a report (XLSX / PDF through the audit report writers)."""

from __future__ import annotations

from diamante.core.i18n import t
from diamante.modules.audit_reports.model import Column, Report, Table
from diamante.modules.compare import words
from diamante.modules.compare.diff import SECTION_ATTRS, Comparison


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
    # attributes: the label first, the name the server uses in the last column
    attr_columns = [*columns, Column("attr", "cmp.col.attr", width=34)]
    kind = comparison.kind
    tables = []
    for section in comparison.sections:
        rows = []
        for row in sorted(section.rows, key=lambda r, s=section.id: words.sort_key(kind, s, r)):
            if only_differences and not row.differs:
                continue
            # The PDF fonts have no check mark: write "yes" for keys without values.
            cells = words.cells(kind, section.id, row, present=t("report.yes"))
            item = {
                "key": words.key_text(kind, section.id, row.key),
                "status": status_text(row.status),
                "attr": row.key,
            }
            item.update({f"e{i}": cell for i, cell in enumerate(cells)})
            rows.append(item)
        shown = attr_columns if section.id == SECTION_ATTRS else columns
        tables.append(Table(section_title(section.id), shown, rows))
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
