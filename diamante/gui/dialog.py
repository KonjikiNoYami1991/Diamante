"""Base class for Diamante dialogs.

CustomTkinter's ``CTkToplevel`` schedules its own callbacks (~200 ms) right after
creation. With Tk 9 (e.g. Python 3.15 on Windows) destroying a *transient* toplevel before
those callbacks have run crashes the Tcl interpreter (access violation). A dialog closed
that fast (Escape, a double click) is therefore hidden at once and really destroyed only
when it is old enough.
"""

from __future__ import annotations

import time
import tkinter as tk
from typing import Any

import customtkinter as ctk

MIN_LIFETIME_MS = 400


class Dialog(ctk.CTkToplevel):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._born = time.monotonic()
        self._closing = False

    def destroy(self) -> None:
        age_ms = (time.monotonic() - self._born) * 1000
        if not self._closing and age_ms < MIN_LIFETIME_MS:
            self._closing = True
            try:
                self.withdraw()
                self.grab_release()
                self.after(int(MIN_LIFETIME_MS - age_ms) + 10, self._really_destroy)
            except tk.TclError:  # window already gone: destroy now
                self._really_destroy()
            return
        self._really_destroy()

    def _really_destroy(self) -> None:
        super().destroy()
