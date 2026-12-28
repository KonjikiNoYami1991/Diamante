"""Bulk account changes from a CSV file: one row per account.

Columns (the header names them; ``,`` or ``;`` as separator, UTF-8):

* ``account`` (required, first): the account address.
* one column per attribute (``zimbraCOSId`` excluded: use ``cos``): the cell is
  the new value; an **empty cell leaves the attribute as it is**; ``(empty)`` removes it.
  ``name[]`` (e.g. ``zimbraMailForwardingAddress[]``) takes several values separated by
  ``;``. Attributes are checked against :mod:`diamante.modules.bulk.rules`.
* ``cos``: the class of service by name.
* ``+alias`` / ``-alias``: aliases to add / remove, separated by ``;``.
* ``+liste`` / ``-liste`` (also ``+lists`` / ``-lists``): lists to join / leave.

Each row becomes a plan built from the account's current state (only real differences
become steps); rows are previewed one by one, then run (or dry-run) one by one: a failing
row does not stop the others.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from diamante.core.errors import DiamanteError
from diamante.core.i18n import t, tr
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.core.writes import PlannedChange
from diamante.modules.accounts import api as acc_api
from diamante.modules.accounts import plans
from diamante.modules.bulk import api
from diamante.modules.bulk.rules import check_writable

ACCOUNT = "account"
COS = "cos"
CLEAR = "(empty)"
MULTI = "[]"
MAX_ROWS = 5000
LIST_COLUMNS = {
    "+alias": "add_aliases",
    "-alias": "remove_aliases",
    "+liste": "add_lists",
    "-liste": "remove_lists",
    "+lists": "add_lists",
    "-lists": "remove_lists",
    "+list": "add_lists",
    "-list": "remove_lists",
}


@dataclass
class CsvRow:
    line: int
    account: str
    attrs: dict[str, list[str]] = field(default_factory=dict)  # [] = remove
    cos: str = ""
    add_aliases: list[str] = field(default_factory=list)
    remove_aliases: list[str] = field(default_factory=list)
    add_lists: list[str] = field(default_factory=list)
    remove_lists: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (
            self.attrs
            or self.cos
            or self.add_aliases
            or self.remove_aliases
            or self.add_lists
            or self.remove_lists
        )


def _split(cell: str) -> list[str]:
    return [v.strip() for v in cell.split(";") if v.strip()]


def parse_csv(text: str) -> list[CsvRow]:
    """Rows of a bulk CSV; raises ValueError on a bad header or a bad row."""
    text = text.lstrip("﻿")
    if not text.strip():
        raise ValueError(t("csv.err.empty"))
    first_line = text.splitlines()[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = [h.strip() for h in next(reader)]
    if not header or header[0].lower() != ACCOUNT:
        raise ValueError(t("csv.err.first"))
    lowered = [h.lower() for h in header]
    if len(set(lowered)) != len(lowered):
        raise ValueError(t("csv.err.twice_col"))
    for name in header[1:]:
        if not name:
            raise ValueError(t("csv.err.no_name"))
        if name.lower() in LIST_COLUMNS or name.lower() == COS:
            continue
        check_writable(name.removesuffix(MULTI))
        if name.removesuffix(MULTI) == "zimbraCOSId":
            raise ValueError(t("csv.err.cos_col"))
    rows: list[CsvRow] = []
    seen: set[str] = set()
    for number, cells in enumerate(reader, start=2):
        if not any(c.strip() for c in cells):
            continue
        if len(cells) > len(header):
            raise ValueError(t("csv.err.cells", line=number))
        cells = cells + [""] * (len(header) - len(cells))
        account = acc_api.validate_email(cells[0], tr("account on line {number}", number=number))
        if account.lower() in seen:
            raise ValueError(t("csv.err.twice_row", line=number, account=account))
        seen.add(account.lower())
        row = CsvRow(number, account)
        for name, cell in zip(header[1:], cells[1:], strict=True):
            cell = cell.strip()
            if not cell:
                continue
            low = name.lower()
            if low in LIST_COLUMNS:
                values = [acc_api.validate_email(v, name) for v in _split(cell)]
                getattr(row, LIST_COLUMNS[low]).extend(values)
            elif low == COS:
                row.cos = cell
            elif cell == CLEAR:
                row.attrs[name.removesuffix(MULTI)] = []
            elif name.endswith(MULTI):
                row.attrs[name.removesuffix(MULTI)] = _split(cell)
            else:
                row.attrs[name] = [cell]
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise ValueError(t("csv.err.rows", max=MAX_ROWS))
    if not rows:
        raise ValueError(t("csv.err.no_rows"))
    return rows


def plan_row(client: SoapClient, row: CsvRow, cos_ids: dict[str, str] | None = None) -> plans.Plan:
    """The plan of one row, from the account's current state (read-only calls)."""
    obj = api.get_account_own(client, row.account)
    if not obj.id:
        raise ValueError(t("csv.err.account", account=row.account))
    account = acc_api.Account(obj.name, obj.id, obj.attrs)
    plan = plans.Plan(title=t("csv.title", line=row.line, name=obj.name), account=obj.name)
    changes = {k: v for k, v in row.attrs.items() if sorted(v) != sorted(obj.attrs.get(k, []))}
    if row.cos:
        cos_ids = (
            cos_ids if cos_ids is not None else {c.name: c.id for c in acc_api.all_cos(client)}
        )
        if row.cos not in cos_ids:
            raise ValueError(t("onp.err.cos", name=row.cos))
        if obj.attrs.get("zimbraCOSId", []) != [cos_ids[row.cos]]:
            changes["zimbraCOSId"] = [cos_ids[row.cos]]
    if changes:
        previous = {k: obj.attrs.get(k, []) for k in changes}
        shown = {k: ([row.cos] if k == "zimbraCOSId" else v) for k, v in changes.items()}
        plan.steps.append(
            plans.Step(
                PlannedChange(
                    "bulk.account.modify",
                    obj.name,
                    t("csv.set", n=len(changes), name=obj.name),
                    tuple(
                        plans.change_line(k, previous[k], v, "account")
                        if k != "zimbraCOSId"
                        else f"{plans._label(k)}: {plans._show(previous[k])} → {v[0]}"
                        for k, v in shown.items()
                    ),
                    {
                        "account_id": obj.id,
                        "attrs": changes,
                        "previous": previous,
                        "line": row.line,
                    },
                ),
                run=lambda c: api.modify_account(c, obj.id, changes, copying=False),
                rollback=plans.restore_note(previous),
            )
        )
    elif row.attrs or row.cos:
        plan.notes.append(t("csv.same"))
    for sub in (
        plans.plan_aliases(account, row.add_aliases, row.remove_aliases)
        if row.add_aliases or row.remove_aliases
        else None,
        plans.plan_lists(client, account, row.add_lists, row.remove_lists)
        if row.add_lists or row.remove_lists
        else None,
    ):
        if sub is not None:
            plan.steps += sub.steps
            plan.notes += sub.notes
    return plan


@dataclass
class RowPlan:
    row: CsvRow
    plan: plans.Plan | None
    error: str = ""


def preview(client: SoapClient, rows: list[CsvRow]) -> list[RowPlan]:
    """Read every account and build its plan (read-only)."""
    cos_ids: dict[str, str] | None = None
    if any(r.cos for r in rows):
        cos_ids = {c.name: c.id for c in acc_api.all_cos(client)}
    out = []
    for row in rows:
        try:
            out.append(RowPlan(row, plan_row(client, row, cos_ids)))
        except (ValueError, DiamanteError) as exc:
            out.append(RowPlan(row, None, str(redact(str(exc)))))
    return out


def template(attrs: list[str] | None = None) -> str:
    """An example header (and one example row) for a bulk CSV."""
    columns = [ACCOUNT, *(attrs or ["description"]), COS, "+alias", "-alias", "+liste", "-liste"]
    return (
        ",".join(columns)
        + "\n"
        + ",".join(["user@example.org", *([""] * (len(columns) - 1))])
        + "\n"
    )
