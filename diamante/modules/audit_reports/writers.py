"""Write a :class:`Report` to XLSX (openpyxl) and PDF (reportlab)."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from diamante import APP_NAME, TRADEMARK_NOTICE, __version__
from diamante.core.i18n import t, tr
from diamante.modules.audit_reports.model import Column, Report

PDF_MAX_ROWS = 5000
MB = 1024 * 1024
FORMATS = ("xlsx", "pdf")


# --------------------------------------------------------------------------- values
def _local(dt: datetime | None) -> datetime | None:
    return dt.astimezone().replace(tzinfo=None) if dt else None


def display_value(col: Column, value: Any) -> str:
    """Human-readable text for PDF and GUI previews."""
    if value is None or value == "":
        return ""
    if col.kind == "bool":
        return t("report.yes") if value else t("report.no")
    if col.kind == "datetime":
        return _local(value).strftime("%Y-%m-%d %H:%M")
    if col.kind == "bytes":
        return f"{value / MB:,.1f}"
    if col.kind == "percent":
        return f"{value:.1f}%"
    return str(value)


def _header(col: Column) -> str:
    text = col.label or t(col.header_key)
    return f"{text} (MB)" if col.kind == "bytes" else text


def info_rows(report: Report) -> list[tuple[str, str]]:
    rows = [
        (t("report.info.report"), t(report.title_key)),
        (t("report.info.profile"), report.profile_name),
        (t("report.info.server"), report.host),
        (t("report.info.generated"), _local(report.generated_at).strftime("%Y-%m-%d %H:%M")),
        (t("report.info.tool"), f"{APP_NAME} {__version__}"),
    ]
    for key, value in report.params.items():
        shown = (
            (t("report.yes") if value else t("report.no"))
            if isinstance(value, bool)
            else str(value)
        )
        rows.append((t(f"report.param.{key}"), shown))
    for table in report.tables:
        rows.append((t(table.name_key), t("report.info.rows", count=len(table.rows))))
    return rows


# --------------------------------------------------------------------------- XLSX
_SHEET_BAD = re.compile(r"[\[\]:*?/\\]")
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")


def _sheet_title(name: str, used: set[str]) -> str:
    base = _SHEET_BAD.sub("_", name)[:31] or "Sheet"
    title, n = base, 2
    while title.lower() in used:
        suffix = f" ({n})"
        title, n = base[: 31 - len(suffix)] + suffix, n + 1
    used.add(title.lower())
    return title


def _set_cell(ws: Any, row: int, col_idx: int, col: Column, value: Any) -> None:
    cell = ws.cell(row=row, column=col_idx)
    if value is None or value == "":
        return
    if col.kind == "datetime":
        cell.value = _local(value)
        cell.number_format = "yyyy-mm-dd hh:mm"
    elif col.kind == "bytes":
        cell.value = round(value / MB, 1)
        cell.number_format = "#,##0.0"
    elif col.kind == "percent":
        cell.value = value / 100.0
        cell.number_format = "0.0%"
    elif col.kind == "bool":
        cell.value = t("report.yes") if value else t("report.no")
    elif col.kind in ("int", "float"):
        cell.value = value
    else:
        cell.value = str(value)
        # Server data must never become a formula (CSV/formula injection).
        cell.data_type = "s"


def write_xlsx(report: Report, path: Path) -> Path:
    wb = Workbook()
    used: set[str] = set()
    info = wb.active
    info.title = _sheet_title(t("report.sheet.info"), used)
    info["A1"] = t(report.title_key)
    info["A1"].font = Font(size=14, bold=True)
    for i, (label, value) in enumerate(info_rows(report), start=3):
        info.cell(row=i, column=1, value=label).font = Font(bold=True)
        cell = info.cell(row=i, column=2, value=value)
        cell.data_type = "s"
    row = len(info_rows(report)) + 4
    for note in report.notes:
        info.cell(row=row, column=1, value=t(note)).alignment = Alignment(wrap_text=True)
        info.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
        info.row_dimensions[row].height = 45
        row += 1
    info.cell(row=row + 1, column=1, value=tr(TRADEMARK_NOTICE)).font = Font(italic=True, size=8)
    info.column_dimensions["A"].width = 32
    info.column_dimensions["B"].width = 60

    for table in report.tables:
        ws = wb.create_sheet(_sheet_title(t(table.name_key), used))
        for c, col in enumerate(table.columns, start=1):
            cell = ws.cell(row=1, column=c, value=_header(col))
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = HEADER_FILL
            ws.column_dimensions[get_column_letter(c)].width = max(col.width, 8)
        for r, item in enumerate(table.rows, start=2):
            for c, col in enumerate(table.columns, start=1):
                _set_cell(ws, r, c, col, item.get(col.key))
        ws.freeze_panes = "A2"
        if table.rows:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(table.columns))}{len(table.rows) + 1}"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# --------------------------------------------------------------------------- PDF
def _para(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text), style)


def write_pdf(report: Report, path: Path) -> Path:
    styles = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=styles["BodyText"], fontSize=7, leading=8.5)
    head = ParagraphStyle("head", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")
    page_w, page_h = landscape(A4)
    margin = 12 * mm
    usable = page_w - 2 * margin
    title = t(report.title_key)

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(
            margin, 7 * mm, f"{APP_NAME} {__version__} - {title} - {report.profile_name}"
        )
        canvas.drawRightString(page_w - margin, 7 * mm, t("report.page", n=doc.page))
        canvas.restoreState()

    story: list[Any] = [Paragraph(escape(title), styles["Title"])]
    info = LongTable(
        [[_para(k, cell), _para(v, cell)] for k, v in info_rows(report)],
        colWidths=[60 * mm, usable - 60 * mm],
    )
    info.setStyle(
        TableStyle(
            [("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        )
    )
    story += [info, Spacer(1, 4 * mm)]
    story += [_para(t(n), styles["BodyText"]) for n in report.notes]

    for table in report.tables:
        story += [Spacer(1, 6 * mm), Paragraph(escape(t(table.name_key)), styles["Heading2"])]
        rows = table.rows[:PDF_MAX_ROWS]
        if len(table.rows) > PDF_MAX_ROWS:
            story.append(
                _para(
                    t("report.pdf_truncated", shown=PDF_MAX_ROWS, total=len(table.rows)),
                    styles["BodyText"],
                )
            )
        if not rows:
            story.append(_para(t("report.no_rows"), styles["BodyText"]))
            continue
        total_w = sum(c.width for c in table.columns)
        widths = [usable * c.width / total_w for c in table.columns]
        data = [[_para(_header(c), head) for c in table.columns]]
        data += [[_para(display_value(c, r.get(c.key)), cell) for c in table.columns] for r in rows]
        lt = LongTable(data, colWidths=widths, repeatRows=1)
        lt.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#F2F2F2")],
                    ),
                ]
            )
        )
        story.append(lt)
    story += [Spacer(1, 6 * mm), _para(tr(TRADEMARK_NOTICE), cell)]

    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=(page_w, page_h),
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=14 * mm,
        title=title,
        author=f"{APP_NAME} {__version__}",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return path


def write(report: Report, folder: Path, formats: tuple[str, ...] = FORMATS) -> list[Path]:
    out = []
    for fmt in formats:
        target = folder / f"{report.file_stem()}.{fmt}"
        if fmt == "xlsx":
            out.append(write_xlsx(report, target))
        elif fmt == "pdf":
            out.append(write_pdf(report, target))
        else:
            raise ValueError(tr("Unknown format: {fmt}", fmt=fmt))
    return out
