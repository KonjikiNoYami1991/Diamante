"""Calendars tab (CustomTkinter): free/busy of several people and their common free slots.

The grid is text (one character per step, explained by a legend), so it reads the same
with a screen reader, in high contrast and when printed; the common free slots are a
plain list underneath.
"""

from __future__ import annotations

from datetime import date, time
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.gui.util import run_in_background
from diamante.modules.calendar.api import Slot
from diamante.modules.calendar.freebusy import Window, common_free, render_text
from diamante.modules.calendar.session import read_freebusy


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


class CalendarTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self._busy = False
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(5, weight=1)

        ctk.CTkLabel(self, text=t("cal.people")).grid(row=0, column=0, sticky="nw", pady=4)
        self.people = ctk.CTkTextbox(self, height=70)
        self.people.grid(row=0, column=1, sticky="ew", pady=4)

        when = ctk.CTkFrame(self, fg_color="transparent")
        when.grid(row=1, column=0, columnspan=2, sticky="w", pady=2)
        self.first = self._entry(when, t("cal.from"), date.today().isoformat(), 100)
        self.days = self._entry(when, t("cal.days"), "5", 50)
        self.day_start = self._entry(when, t("cal.day_start"), "09:00", 60)
        self.day_end = self._entry(when, t("cal.day_end"), "18:00", 60)

        opts = ctk.CTkFrame(self, fg_color="transparent")
        opts.grid(row=2, column=0, columnspan=2, sticky="w", pady=2)
        ctk.CTkLabel(opts, text=t("cal.step")).pack(side="left")
        self.step = ctk.StringVar(value="30")
        ctk.CTkOptionMenu(opts, values=["15", "30", "60"], variable=self.step, width=70).pack(
            side="left", padx=(4, 12)
        )
        self.minimum = self._entry(opts, t("cal.min"), "30", 50)
        self.weekends = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts, text=t("cal.weekends"), variable=self.weekends).pack(
            side="left", padx=(0, 12)
        )
        self.tentative_free = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(opts, text=t("cal.tentative_free"), variable=self.tentative_free).pack(
            side="left"
        )

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 2))
        self.run_btn = ctk.CTkButton(bar, text=t("cal.run"), command=self.run)
        self.run_btn.pack(side="left")
        self.status = ctk.CTkLabel(bar, text=t("cal.hint"), justify="left")
        self.status.pack(side="left", padx=10)

        ctk.CTkLabel(self, text=t("cal.legend"), justify="left").grid(
            row=4, column=0, columnspan=2, sticky="w"
        )
        self.output = ctk.CTkTextbox(self, wrap="none", font=ctk.CTkFont(family="Consolas"))
        self.output.grid(row=5, column=0, columnspan=2, sticky="nsew", pady=(4, 0))
        self.output.configure(state="disabled")

    @staticmethod
    def _entry(parent: Any, label: str, value: str, width: int) -> ctk.CTkEntry:
        ctk.CTkLabel(parent, text=label).pack(side="left")
        entry = ctk.CTkEntry(parent, width=width)
        entry.insert(0, value)
        entry.pack(side="left", padx=(4, 12))
        return entry

    # -- inputs --------------------------------------------------------------
    def window(self) -> Window:
        """The window from the form; raises ValueError with a readable message."""
        try:
            first = date.fromisoformat(self.first.get().strip())
            days = int(self.days.get().strip())
            start = time.fromisoformat(self.day_start.get().strip())
            end = time.fromisoformat(self.day_end.get().strip())
        except ValueError as exc:
            raise ValueError(t("cal.bad_form")) from exc
        return Window(
            first,
            days,
            start,
            end,
            skip_weekends=not self.weekends.get(),
            step_minutes=int(self.step.get()),
        )

    def min_minutes(self) -> int:
        try:
            value = int(self.minimum.get().strip())
        except ValueError as exc:
            raise ValueError(t("cal.bad_form")) from exc
        if value < 1:
            raise ValueError(t("cal.bad_form"))
        return value

    # -- run -------------------------------------------------------------------
    def run(self) -> None:
        if self._busy or self.profile is None:
            return
        people = people_from(self.people.get("1.0", "end"))
        if not people:
            self.status.configure(text=t("cal.no_people"))
            return
        try:
            window = self.window()
            minimum = self.min_minutes()
        except ValueError as exc:
            self.status.configure(text=str(exc))
            return
        profile = self.profile
        try:  # keyring on the Tk thread
            password = secrets.require_password(profile.id)
        except DiamanteError as exc:
            self.status.configure(text=str(exc))
            return
        self._busy = True
        self.run_btn.configure(state="disabled")
        self.status.configure(text=t("cal.running"))

        def work() -> dict[str, list[Slot]]:
            return read_freebusy(profile, lambda: password, people, window)

        def done(result: Any, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            self._busy = False
            self.run_btn.configure(state="normal")
            if error is not None:
                self.status.configure(text=t("cal.failed", detail=str(redact(str(error)))))
                return
            self.show(result, window, minimum)

        run_in_background(self, work, done)

    def show(self, slots: dict[str, list[Slot]], window: Window, minimum: int) -> None:
        free = common_free(
            slots, window, min_minutes=minimum, tentative_is_busy=not self.tentative_free.get()
        )
        labels = {d.isoformat(): day_label(d) for d in window.dates()}
        lines = render_text(slots, window, labels)
        lines.append(t("cal.common_free", count=len(free)))
        lines += [f"  {day_label(s.date())}  {s:%H:%M} - {e:%H:%M}" for s, e in free]
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("end", "\n".join(lines) + "\n")
        self.output.configure(state="disabled")
        self.status.configure(text=t("cal.common_free", count=len(free)))
