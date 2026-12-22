"""Calendars page (Qt): free/busy of several people and their common free slots.

The grid is text (one character per step, explained by a legend), so it reads the same
with a screen reader, in high contrast and when printed; the common free slots are a
table next to it (copy / right-click to paste them into an invitation).
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QPlainTextEdit,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTimeEdit,
)

from diamante.core.i18n import t
from diamante.modules.calendar import MODULE_ID
from diamante.modules.calendar.api import Slot
from diamante.modules.calendar.freebusy import CELL, Window, common_free, render_text, timeline
from diamante.modules.calendar.session import read_freebusy
from diamante.qt import theme
from diamante.qt.page import ModulePage, fit_columns, make_tree, tree_item
from diamante.qt.widgets import add_row, muted


def day_label(day: date) -> str:
    return f"{t(f'cal.weekday.{day.weekday()}')} {day.isoformat()}"


def people_from(text: str) -> list[str]:
    """Addresses separated by commas, semicolons, spaces or new lines (duplicates removed)."""
    out: list[str] = []
    for part in text.replace(";", ",").replace("\n", ",").replace(" ", ",").split(","):
        part = part.strip()
        if part and part.lower() not in {p.lower() for p in out}:
            out.append(part)
    return out


STATE_COLOUR = {  # background tint of a cell; the symbol and the tooltip say it in words
    "busy": "danger_text",
    "unavailable": "danger_text",
    "tentative": "warning_text",
    "nodata": "muted",
}


class FreeBusyTable(QTableWidget):
    """Free/busy side by side: a row per person under each day, a column per step,
    hours in the header; each cell has a symbol, a tint and a tooltip in words."""

    def __init__(self) -> None:
        super().__init__()
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.verticalHeader().setVisible(False)
        self.setShowGrid(False)
        self._lines: list[str] = []

    def show_timeline(
        self, slots: dict[str, list[Slot]], window: Window, labels: dict[str, str]
    ) -> None:
        self._lines = render_text(slots, window, labels)
        days = timeline(slots, window)
        palette = theme.current()
        cells = window.cells(next(iter(days))) if days else []
        self.clear()
        self.setColumnCount(1 + len(cells))
        hours = [s.strftime("%H") if s.minute == 0 else "" for s, _e in cells]
        self.setHorizontalHeaderLabels([t("cal.col.person"), *hours])
        self.setRowCount(sum(1 + len(rows) for rows in days.values()))
        row = 0
        for day, rows in days.items():
            head = QTableWidgetItem(labels.get(day.isoformat(), day.isoformat()))
            font = QFont(head.font())
            font.setBold(True)
            head.setFont(font)
            self.setItem(row, 0, head)
            self.setSpan(row, 0, 1, self.columnCount())
            row += 1
            day_cells = window.cells(day)
            for person, states in rows.items():
                self.setItem(row, 0, QTableWidgetItem(person))
                for c, state in enumerate(states, start=1):
                    item = QTableWidgetItem(CELL[state])
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    s, e = day_cells[c - 1]
                    item.setToolTip(f"{person}, {s:%H:%M}-{e:%H:%M}: {t('cal.state.' + state)}")
                    tint = STATE_COLOUR.get(state)
                    if tint:
                        colour = QColor(getattr(palette, tint))
                        colour.setAlpha(70)
                        item.setBackground(QBrush(colour))
                    self.setItem(row, c, item)
                row += 1
        self.resizeColumnToContents(0)
        for c in range(1, self.columnCount()):
            self.setColumnWidth(c, 22)

    def toPlainText(self) -> str:
        return "\n".join(self._lines)


class CalendarPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "cal.title")
        form_box = QGroupBox(t("cal.search"))
        top = QHBoxLayout(form_box)
        self.people = QPlainTextEdit()
        self.people.setTabChangesFocus(True)
        # how to fill it in: a placeholder, plus the tooltip once something is typed
        self.people.setPlaceholderText(t("cal.hint") + "\nanna@example.org, bruno@example.org")
        self.people.setToolTip(t("cal.hint"))
        self.people.setMaximumHeight(90)
        left = QFormLayout()
        add_row(left, t("cal.people"), self.people)
        top.addLayout(left, 2)

        right = QFormLayout()
        self.first = QDateEdit(QDate.currentDate())
        self.first.setCalendarPopup(True)
        self.first.setDisplayFormat("yyyy-MM-dd")
        add_row(right, t("cal.from"), self.first)
        self.days = QSpinBox()
        self.days.setRange(1, 31)
        self.days.setValue(5)
        add_row(right, t("cal.days"), self.days)
        self.day_start = QTimeEdit(time(9, 0))
        self.day_start.setDisplayFormat("HH:mm")
        add_row(right, t("cal.day_start"), self.day_start)
        self.day_end = QTimeEdit(time(18, 0))
        self.day_end.setDisplayFormat("HH:mm")
        add_row(right, t("cal.day_end"), self.day_end)
        top.addLayout(right, 1)

        opts = QFormLayout()
        self.step = QComboBox()
        self.step.addItems(["15", "30", "60"])
        self.step.setCurrentText("30")
        add_row(opts, t("cal.step"), self.step)
        self.minimum = QSpinBox()
        self.minimum.setRange(5, 600)
        self.minimum.setSingleStep(15)
        self.minimum.setValue(30)
        add_row(opts, t("cal.min"), self.minimum)
        self.weekends = QCheckBox(t("cal.weekends"))
        self.tentative_free = QCheckBox(t("cal.tentative_free"))
        opts.addRow(self.weekends)
        opts.addRow(self.tentative_free)
        top.addLayout(opts, 1)
        self.root.addWidget(form_box)

        self.run_btn = self.primary(self.button("cal.run", self.run))
        self.root.addLayout(self.row(self.run_btn))

        split = QSplitter(Qt.Orientation.Horizontal)
        grid_box = QGroupBox(t("cal.grid"))
        gb = QFormLayout(grid_box)
        gb.addRow(muted(t("cal.legend")))
        self.output = FreeBusyTable()
        self.output.setAccessibleName(t("cal.grid"))
        gb.addRow(self.output)
        split.addWidget(grid_box)
        free_box = QGroupBox(t("cal.free_slots"))
        fb = QFormLayout(free_box)
        self.free = make_tree([t("cal.col.day"), t("cal.col.from"), t("cal.col.to")], multi=True)
        self.free.setAccessibleName(t("cal.free_slots"))
        fit_columns(self.free)  # headers too: none is cut while empty
        fb.addRow(self.free)
        split.addWidget(free_box)
        split.setSizes([760, 320])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.status)
        if hasattr(app, "register_opener"):
            app.register_opener("calendar", MODULE_ID, self.add_person)

    def add_person(self, address: str) -> None:
        """Reopened from "recently used": add the person to the list."""
        people = self.people_list()
        if address.lower() not in {p.lower() for p in people}:
            people.append(address)
        self.people.setPlainText(", ".join(people))
        self.people.setFocus()

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.calendar"), self.people.setFocus)]

    # -- inputs ------------------------------------------------------------------
    def window(self) -> Window:
        start = self.day_start.time().toPython()
        end = self.day_end.time().toPython()
        if end <= start:
            raise ValueError(t("cal.bad_form"))
        return Window(
            self.first.date().toPython(),
            self.days.value(),
            start,
            end,
            skip_weekends=not self.weekends.isChecked(),
            step_minutes=int(self.step.currentText()),
        )

    def people_list(self) -> list[str]:
        return people_from(self.people.toPlainText())

    # -- run ---------------------------------------------------------------------
    def run(self) -> None:
        if self.busy or self.profile is None:
            return
        people = self.people_list()
        if not people:
            self.status.set("warning", t("cal.no_people"))
            return
        try:
            window = self.window()
        except ValueError as exc:
            self.status.set("warning", str(exc))
            return
        minimum = self.minimum.value()
        profile = self.profile
        password = self.guard(self.password)
        if password is None:
            return
        self.start(
            lambda: read_freebusy(profile, password, people, window),
            lambda slots: self.show(slots, window, minimum),
            text=t("cal.running"),
            failed_key="cal.failed",
        )

    def show(self, slots: dict[str, list[Slot]], window: Window, minimum: int) -> None:
        free = common_free(
            slots,
            window,
            min_minutes=minimum,
            tentative_is_busy=not self.tentative_free.isChecked(),
        )
        labels = {d.isoformat(): day_label(d) for d in window.dates()}
        self.output.show_timeline(slots, window, labels)
        self.free.clear()
        for s, e in free:
            self.free.addTopLevelItem(
                tree_item((day_label(s.date()), f"{s:%H:%M}", f"{e:%H:%M}"), (s, e))
            )
        fit_columns(self.free)
        self.status.set("ok" if free else "warning", t("cal.common_free", count=len(free)))
        for person in slots:
            if hasattr(self.app, "remember") and "@" in person:
                self.app.remember("calendar", person)

    def free_slots(self) -> list[tuple[datetime, datetime]]:
        return [
            self.free.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
            for i in range(self.free.topLevelItemCount())
        ]
