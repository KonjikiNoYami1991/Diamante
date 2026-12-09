"""Table export (M17b): XLSX and CSV exactly as shown, never formulas."""

from __future__ import annotations

from datetime import datetime

import pytest
from openpyxl import load_workbook

from diamante.core import tables
from diamante.core.tables import Row

HEADER = ["Name", "Detail"]
ROWS = [
    Row(("Group (2)", ""), 0, True),
    Row(("alice@example.org", '=HYPERLINK("http://x")'), 1),
    Row(("bob@example.org", "+1 555"), 1),
    Row(("carol@example.org", "multi\nline"), 0),
]


def test_csv_safe():
    assert tables.csv_safe("=1+1") == "'=1+1"
    assert tables.csv_safe("@SUM(A1)") == "'@SUM(A1)"
    assert tables.csv_safe("-x") == "'-x" and tables.csv_safe("a-b") == "a-b"
    assert tables.csv_safe("a\r\nb") == "a  b" and tables.csv_safe(None) == ""


def test_file_stem():
    when = datetime(2026, 12, 9, 8, 30)
    assert tables.file_stem("Who has access", when) == "Who has access 2026-12-09 08-30"
    assert tables.file_stem("a/b:c*?", when).startswith("a_b_c ")
    assert tables.file_stem("///", when).startswith("table ")


def test_write_csv(tmp_path):
    path = tables.export_table(tmp_path / "t.csv", "T", HEADER, ROWS)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM: spreadsheet programs read UTF-8
    lines = raw.decode("utf-8-sig").splitlines()
    assert lines[0] == "Name;Detail"
    assert lines[2].startswith("  alice@example.org;")  # child indented
    assert "'=HYPERLINK" in lines[2] and lines[3].endswith(";'+1 555")
    assert lines[4] == "carol@example.org;multi line"


def test_write_xlsx(tmp_path):
    path = tables.export_table(tmp_path / "t.xlsx", "Who: has/access?", HEADER, ROWS)
    wb = load_workbook(path)
    ws = wb.active
    assert ws.title == "Who_ has_access_"
    assert [c.value for c in ws[1]] == HEADER and ws["A1"].font.bold
    assert ws["A2"].font.bold  # a group
    formula = ws["B3"]
    assert formula.value == '=HYPERLINK("http://x")' and formula.data_type == "s"
    assert ws.row_dimensions[3].outlineLevel == 1 and not ws.row_dimensions[5].outlineLevel
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:B5"


def test_unknown_format(tmp_path):
    with pytest.raises(ValueError):
        tables.export_table(tmp_path / "t.txt", "T", HEADER, ROWS)
