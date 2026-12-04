"""About and Settings dialogs."""

from __future__ import annotations

from collections.abc import Callable

import customtkinter as ctk

from diamante import APP_NAME, COPYRIGHT, TAGLINE, TRADEMARK_NOTICE, __version__
from diamante.core.i18n import AVAILABLE_LANGUAGES, t
from diamante.core.profiles import THEMES
from diamante.gui.dialog import Dialog
from diamante.gui.util import center_on, set_window_icon

DIAMOND_GLYPH = "◆"


class AboutDialog(Dialog):
    def __init__(self, master: ctk.CTk) -> None:
        super().__init__(master)
        self.title(t("dialog.about_title"))
        set_window_icon(self)
        self.resizable(False, False)
        ctk.CTkLabel(self, text=DIAMOND_GLYPH, font=ctk.CTkFont(size=56)).pack(pady=(18, 0))
        ctk.CTkLabel(self, text=APP_NAME, font=ctk.CTkFont(size=24, weight="bold")).pack()
        ctk.CTkLabel(self, text=f"{t('about.version')} {__version__}").pack()
        ctk.CTkLabel(self, text=TAGLINE, font=ctk.CTkFont(slant="italic")).pack(pady=(6, 10))
        ctk.CTkLabel(self, text=COPYRIGHT).pack(padx=24)
        ctk.CTkLabel(
            self, text=TRADEMARK_NOTICE, wraplength=420, justify="center", font=ctk.CTkFont(size=11)
        ).pack(padx=24, pady=(10, 4))
        ctk.CTkButton(self, text=t("dialog.close"), command=self.destroy).pack(pady=14)
        center_on(self, master)
        self.transient(master)


class SettingsDialog(Dialog):
    """Language and theme. Applying rebuilds the main window."""

    def __init__(
        self, master: ctk.CTk, language: str, theme: str, on_apply: Callable[[str, str], None]
    ) -> None:
        super().__init__(master)
        self.title(t("dialog.settings_title"))
        set_window_icon(self)
        self.resizable(False, False)
        self.on_apply = on_apply
        self._langs = {t(f"lang.{c}"): c for c in AVAILABLE_LANGUAGES}
        self._themes = {t(f"theme.{c}"): c for c in THEMES}
        lang_label = next(k for k, v in self._langs.items() if v == language)
        theme_label = next(k for k, v in self._themes.items() if v == theme)
        self.language = ctk.StringVar(value=lang_label)
        self.theme = ctk.StringVar(value=theme_label)
        body = ctk.CTkFrame(self)
        body.pack(padx=16, pady=16, fill="both")
        ctk.CTkLabel(body, text=t("form.language")).grid(
            row=0, column=0, sticky="w", padx=8, pady=6
        )
        ctk.CTkOptionMenu(body, values=list(self._langs), variable=self.language).grid(
            row=0, column=1, padx=8, pady=6
        )
        ctk.CTkLabel(body, text=t("form.theme")).grid(row=1, column=0, sticky="w", padx=8, pady=6)
        ctk.CTkOptionMenu(body, values=list(self._themes), variable=self.theme).grid(
            row=1, column=1, padx=8, pady=6
        )
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(padx=16, pady=(0, 16), fill="x")
        ctk.CTkButton(bar, text=t("dialog.save"), command=self._apply).pack(side="right", padx=4)
        ctk.CTkButton(bar, text=t("dialog.cancel"), command=self.destroy).pack(side="right", padx=4)
        center_on(self, master)
        self.transient(master)

    def _apply(self) -> None:
        language = self._langs[self.language.get()]
        theme = self._themes[self.theme.get()]
        self.destroy()
        self.on_apply(language, theme)
