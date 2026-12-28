"""Free/busy of several people side by side, and the slots in which all of them are free.

Pure functions on :class:`~diamante.modules.calendar.api.Slot` lists, in the local time
zone of the machine (working hours are local).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from diamante.core.i18n import tr
from diamante.modules.calendar.api import Slot

BUSY_KINDS = frozenset({"busy", "unavailable"})
# One character per cell of the text timeline; the legend explains them in words.
CELL = {"free": "·", "busy": "█", "tentative": "▒", "unavailable": "█", "nodata": "?"}
PRIORITY = ("busy", "unavailable", "tentative", "nodata", "free")


@dataclass(frozen=True)
class Window:
    """The working time to look at: ``days`` days from ``first_day``."""

    first_day: date
    days: int = 5
    day_start: time = time(9, 0)
    day_end: time = time(18, 0)
    skip_weekends: bool = True
    step_minutes: int = 30

    def __post_init__(self) -> None:
        if self.days < 1 or self.days > 62:
            raise ValueError(tr("Days must be between 1 and 62."))
        if self.day_end <= self.day_start:
            raise ValueError(tr("The working day must end after it starts."))
        if self.step_minutes not in (15, 30, 60):
            raise ValueError(tr("Step must be 15, 30 or 60 minutes."))

    def dates(self) -> list[date]:
        out = []
        for i in range(self.days):
            d = self.first_day + timedelta(days=i)
            if not (self.skip_weekends and d.weekday() >= 5):
                out.append(d)
        return out

    def bounds(self) -> tuple[datetime, datetime]:
        """Whole requested range (local, aware), for the free/busy request."""
        start = datetime.combine(self.first_day, time(0, 0)).astimezone()
        return start, start + timedelta(days=self.days)

    def cells(self, day: date) -> list[tuple[datetime, datetime]]:
        start = datetime.combine(day, self.day_start).astimezone()
        end = datetime.combine(day, self.day_end).astimezone()
        step = timedelta(minutes=self.step_minutes)
        out = []
        while start < end:
            out.append((start, min(start + step, end)))
            start += step
        return out


def cell_kind(slots: list[Slot], start: datetime, end: datetime) -> str:
    """The most significant state of any slot overlapping [start, end)."""
    found = {s.kind for s in slots if s.start < end and s.end > start}
    for kind in PRIORITY:
        if kind in found:
            return kind
    return "free"  # the server sends no slot for time it reports nothing about


def timeline(
    slots_by_person: dict[str, list[Slot]], window: Window
) -> dict[date, dict[str, list[str]]]:
    """For each day, each person's cell states (one per step of the working day)."""
    return {
        day: {
            person: [cell_kind(slots, s, e) for s, e in window.cells(day)]
            for person, slots in slots_by_person.items()
        }
        for day in window.dates()
    }


def common_free(
    slots_by_person: dict[str, list[Slot]],
    window: Window,
    *,
    min_minutes: int = 30,
    tentative_is_busy: bool = True,
) -> list[tuple[datetime, datetime]]:
    """Ranges of working time in which nobody is busy, at least ``min_minutes`` long.

    Time without data for someone ("?") is never counted as free.
    """
    blocking = set(BUSY_KINDS) | {"nodata"}
    if tentative_is_busy:
        blocking.add("tentative")
    out: list[tuple[datetime, datetime]] = []
    for day in window.dates():
        run_start: datetime | None = None
        run_end: datetime | None = None
        for start, end in window.cells(day):
            free = all(
                cell_kind(slots, start, end) not in blocking for slots in slots_by_person.values()
            )
            if free:
                run_start = run_start or start
                run_end = end
            else:
                if run_start and run_end:
                    out.append((run_start, run_end))
                run_start = run_end = None
        if run_start and run_end:
            out.append((run_start, run_end))
    minimum = timedelta(minutes=min_minutes)
    return [(s, e) for s, e in out if e - s >= minimum]


def render_text(
    slots_by_person: dict[str, list[Slot]], window: Window, labels: dict[str, str]
) -> list[str]:
    """A monospace grid: one block per day, one row per person, a header with hours."""
    width = max((len(p) for p in slots_by_person), default=0)
    lines = []
    for day, rows in timeline(slots_by_person, window).items():
        cells = window.cells(day)
        per_hour = 60 // window.step_minutes
        header = "".join(
            (s.strftime("%H") + " " * per_hour)[:per_hour]
            for i, (s, _e) in enumerate(cells)
            if i % per_hour == 0
        )
        lines.append(f"{labels.get(day.isoformat(), day.isoformat())}")
        lines.append(f"  {'':<{width}}  {header}")
        for person, states in rows.items():
            lines.append(f"  {person:<{width}}  {''.join(CELL[k] for k in states)}")
        lines.append("")
    return lines
