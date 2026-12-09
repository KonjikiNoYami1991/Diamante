"""Audit reports module (read-only): inactive accounts, grants, shares, DL membership,
quota usage -> XLSX and PDF."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import platformdirs

from diamante.modules import ModuleInfo, register

MODULE_ID = "audit_reports"


def default_output_folder(profile: Any) -> Path:
    """The profile's report folder, or ``<Documents>/Diamante reports``."""
    if getattr(profile, "report_output_folder", None):
        return Path(profile.report_output_folder).expanduser()
    return Path(platformdirs.user_documents_dir()) / "Diamante reports"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.audit_reports.gui import ReportsTab

    tab = ReportsTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.audit_reports.qt import ReportsPage

    return ReportsPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="report.module_title",
    description_key="report.module_description",
    requires_admin=True,
    required_rights=("global admin (domain admin: limited to own domains)",),
    writes=False,
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
