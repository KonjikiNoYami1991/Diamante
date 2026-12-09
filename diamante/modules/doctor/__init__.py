"""Doctor module (read-only): consistency of the directory, leftover access of closed
accounts, inactive administrators, the server's TLS certificate and the mail DNS records
of the domains, each finding with an explanation."""

from __future__ import annotations

from typing import Any

from diamante.modules import ModuleInfo, register

MODULE_ID = "doctor"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.doctor.gui import DoctorTab

    tab = DoctorTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.doctor.qt import DoctorPage

    return DoctorPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="doc.title",
    description_key="doc.description",
    requires_admin=False,  # certificate and DNS work with any profile
    required_rights=(
        "admin for the directory and access checks (SearchDirectory, GetGrants, GetShareInfo)",
    ),
    writes=False,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
