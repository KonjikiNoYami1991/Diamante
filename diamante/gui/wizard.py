"""First-run wizard: create a profile, test the connection, then save."""

from __future__ import annotations

from collections.abc import Callable

import customtkinter as ctk

from diamante.core.i18n import t
from diamante.core.profiles import Profile, ProfileStore
from diamante.gui.profile_editor import ProfileDialog


def open_first_run_wizard(
    master: ctk.CTk, store: ProfileStore, on_saved: Callable[[Profile], None]
) -> ProfileDialog:
    return ProfileDialog(
        master,
        store,
        require_test=True,
        intro=t("dialog.wizard_intro"),
        on_saved=on_saved,
    )
