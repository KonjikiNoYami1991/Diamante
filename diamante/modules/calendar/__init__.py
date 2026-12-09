"""Calendars module (read-only): free/busy of several people side by side and the slots
in which they are all free. Calendar permissions and event contents are compared in
the Compare module."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "calendar"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.calendar.gui import CalendarTab

    tab = CalendarTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.calendar.qt import CalendarPage

    return CalendarPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="cal.title",
    description_key="cal.description",
    requires_admin=False,
    required_rights=("any account (the server decides whose free/busy is visible)",),
    writes=False,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
