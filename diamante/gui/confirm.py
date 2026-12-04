"""Confirmation dialog for write actions: shows exactly what will change."""

from __future__ import annotations

import contextlib
from typing import Any

import customtkinter as ctk

from diamante.core.i18n import t
from diamante.core.writes import PlannedChange
from diamante.gui import themes
from diamante.gui.dialog import Dialog
from diamante.gui.util import center_on, set_window_icon


class ConfirmDialog(Dialog):
    """Modal. ``result`` is True only if the user pressed the confirm button.

    The confirm button is disabled until the "I have checked" box is ticked, so a
    stray Enter key can never start a write.
    """

    def __init__(self, master: Any, change: PlannedChange, *, dry_run: bool) -> None:
        super().__init__(master)
        self.result = False
        self.title(t("write.confirm_title"))
        set_window_icon(self)
        self.geometry("640x420")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        head = t("write.dry_run_notice") if dry_run else t("write.confirm_heading")
        ctk.CTkLabel(
            self,
            text=head,
            text_color=themes.WARNING if dry_run else themes.DANGER,
            font=ctk.CTkFont(weight="bold"),
            wraplength=600,
            justify="left",
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(12, 6))
        box = ctk.CTkTextbox(self, wrap="none")
        box.grid(row=1, column=0, sticky="nsew", padx=12)
        box.insert("end", "\n".join(change.describe(max_lines=500)))
        box.configure(state="disabled")

        self.checked = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            self, text=t("write.checked"), variable=self.checked, command=self._toggle
        ).grid(row=2, column=0, sticky="w", padx=12, pady=8)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=3, column=0, sticky="e", padx=12, pady=(0, 12))
        ctk.CTkButton(bar, text=t("dialog.cancel"), command=self.destroy).pack(
            side="right", padx=(6, 0)
        )
        self.ok_btn = ctk.CTkButton(
            bar,
            text=t("write.dry_run_button") if dry_run else t("write.confirm_button"),
            fg_color=themes.WARNING if dry_run else themes.DANGER,
            command=self._ok,
            state="disabled",
        )
        self.ok_btn.pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        center_on(self, master)
        self.transient(master.winfo_toplevel())
        self.after(50, self._grab)

    def _grab(self) -> None:
        # The window may not be viewable yet, or may already be closed.
        with contextlib.suppress(Exception):
            self.grab_set()

    def _toggle(self) -> None:
        self.ok_btn.configure(state="normal" if self.checked.get() else "disabled")

    def _ok(self) -> None:
        if self.checked.get():
            self.result = True
            self.destroy()


def ask_confirmation(master: Any, change: PlannedChange, *, dry_run: bool) -> bool:
    dialog = ConfirmDialog(master, change, dry_run=dry_run)
    master.wait_window(dialog)
    return dialog.result
