"""Mailbox browser and export: folders, search, message preview, export to EML + PDF +
attachments (``.p7m`` content extracted). Another user's mailbox is opened through
delegated access (admin profile, write mode, confirmation, audit log)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import platformdirs

from diamante.modules import ModuleInfo, register

MODULE_ID = "mailbox"


def default_export_folder() -> Path:
    return Path(platformdirs.user_documents_dir()) / "Diamante exports"


def _gui_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.mailbox.gui import MailboxTab

    tab = MailboxTab(parent, app)
    tab.pack(fill="both", expand=True)
    return tab


def _qt_factory(parent: Any, app: Any) -> Any:
    from diamante.modules.mailbox.qt import MailboxPage

    return MailboxPage(app)


INFO = ModuleInfo(
    id=MODULE_ID,
    title_key="mbx.title",
    description_key="mbx.description",
    requires_admin=False,
    required_rights=("mailbox owner, or global admin (delegated authentication)",),
    writes=False,  # reads only; delegated access still goes through the write gate
    gui_factory=_gui_factory,
    qt_factory=_qt_factory,
)


def register_module() -> ModuleInfo:
    return register(INFO)
