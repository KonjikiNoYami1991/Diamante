"""Three UI themes: light, dark, high contrast."""

from __future__ import annotations

from pathlib import Path

import customtkinter as ctk

THEME_DIR = Path(__file__).resolve().parent / "themes"

# Semantic colours used outside the CTk theme files (badges, status text).
DANGER = "#C62828"
WARNING = "#B26A00"
OK = "#2E7D32"
ON_BADGE = "#FFFFFF"


def apply_theme(name: str) -> None:
    """Apply a theme. Widgets created afterwards pick it up (the app rebuilds its UI)."""
    if name == "high_contrast":
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme(str(THEME_DIR / "high_contrast.json"))
    elif name == "light":
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
    else:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")


def root_background() -> str | tuple[str, str]:
    return ctk.ThemeManager.theme["CTk"]["fg_color"]
