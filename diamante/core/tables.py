"""Export a table exactly as shown (M17b): to XLSX (openpyxl) or CSV. Local only.

A table is a header and rows; a row has a depth (0 for a top-level row, 1 for its
children...) so grouped tables keep their structure: in XLSX the children are an
outline level under their group (collapsible, groups in bold), in CSV the first cell
of a child is indented by two spaces per level.

Cells are always written as text: data that comes from the server (display names,
subjects...) must never become a spreadsheet formula (CSV/formula injection).
"""

from __future__ import annotations

import csv
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from diamante import APP_NAME, __version__
from diamante.core.i18n import tr

FORMATS = ("xlsx", "csv")
CSV_DELIMITER = ";"  # what spreadsheet programs expect with Italian regional settings
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_SHEET_BAD = re.compile(r"[\[\]:*?/\\]")
_FILE_BAD = re.compile(r"[^\w.\- ]+")
MAX_WIDTH = 60


@dataclass(frozen=True)
class Row:
    cells: tuple[str, ...]
    depth: int = 0
    group: bool = False  # has children shown under it


def csv_safe(value: object) -> str:
    """A cell that spreadsheet programs will not run as a formula."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    return "'" + text if text.startswith(_FORMULA_START) else text


def file_stem(title: str, when: datetime | None = None) -> str:
    """A safe file name for an export: ``<title> <yyyy-mm-dd hh-mm>``."""
    when = when or datetime.now()
    base = _FILE_BAD.sub("_", title).strip(" ._") or "table"
    return f"{base[:60]} {when:%Y-%m-%d %H-%M}"


def write_csv(path: Path, header: Sequence[str], rows: Sequence[Row]) -> Path:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=CSV_DELIMITER)
        writer.writerow([csv_safe(h) for h in header])
        for row in rows:
            cells = list(row.cells)
            if cells and row.depth:
                cells[0] = "  " * row.depth + cells[0]
            writer.writerow([csv_safe(c) for c in cells])
    return path


def write_xlsx(path: Path, title: str, header: Sequence[str], rows: Sequence[Row]) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = _SHEET_BAD.sub("_", title)[:31] or "Sheet"
    wb.properties.creator = f"{APP_NAME} {__version__}"
    wb.properties.title = title
    bold = Font(bold=True)
    widths = [len(h) for h in header]
    for c, name in enumerate(header, start=1):
        cell = ws.cell(row=1, column=c, value=str(name))
        cell.data_type = "s"
        cell.font = bold
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row.cells, start=1):
            if value == "":
                continue
            cell = ws.cell(row=r, column=c, value=str(value))
            cell.data_type = "s"  # never a formula
            if row.group:
                cell.font = bold
            if c <= len(widths):
                widths[c - 1] = max(widths[c - 1], len(str(value)) + 2 * row.depth)
        if row.depth:
            ws.row_dimensions[r].outlineLevel = min(row.depth, 7)
    for c, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(c)].width = min(max(width + 2, 8), MAX_WIDTH)
    ws.freeze_panes = "A2"
    if header and rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{len(rows) + 1}"
    ws.sheet_properties.outlinePr.summaryBelow = False  # groups are above their rows
    wb.save(path)
    return path


def export_table(path: Path, title: str, header: Sequence[str], rows: Sequence[Row]) -> Path:
    """Write by the file's extension (.xlsx or .csv)."""
    suffix = path.suffix.lower().lstrip(".")
    if suffix == "xlsx":
        return write_xlsx(path, title, header, rows)
    if suffix == "csv":
        return write_csv(path, header, rows)
    raise ValueError(tr("Unknown export format: {path}", path=path.suffix or "(none)"))
