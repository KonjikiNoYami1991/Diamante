"""GUI helpers: background work, window icon, simple dialogs."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def run_in_background(
    widget: tk.Misc,
    work: Callable[[], Any],
    on_done: Callable[[Any, BaseException | None], None],
    poll_ms: int = 100,
) -> None:
    """Run ``work`` in a daemon thread; call ``on_done(result, error)`` on the Tk thread."""
    results: queue.Queue[tuple[Any, BaseException | None]] = queue.Queue(maxsize=1)

    def runner() -> None:
        try:
            results.put((work(), None))
        except BaseException as exc:  # reported to the UI, never swallowed
            results.put((None, exc))

    def poll() -> None:
        try:
            result, error = results.get_nowait()
        except queue.Empty:
            widget.after(poll_ms, poll)
            return
        on_done(result, error)

    threading.Thread(target=runner, daemon=True, name="diamante-worker").start()
    widget.after(poll_ms, poll)


def set_window_icon(window: tk.Wm) -> None:
    """Set the Diamante icon (CTkToplevel overrides it shortly after creation on Windows)."""

    def apply() -> None:
        try:
            if sys.platform.startswith("win"):
                window.iconbitmap(str(ASSETS / "diamante.ico"))
            else:
                image = tk.PhotoImage(file=str(ASSETS / "diamante.png"))
                window.iconphoto(True, image)
                window._diamante_icon = image  # keep a reference
        except (tk.TclError, OSError):
            pass  # icon is cosmetic

    apply()
    window.after(250, apply)


def center_on(window: tk.Toplevel, parent: tk.Misc) -> None:
    window.update_idletasks()
    try:
        x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - window.winfo_height()) // 3
        window.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    except tk.TclError:
        pass
