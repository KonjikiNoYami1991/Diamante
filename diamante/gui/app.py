"""Main window: profile selector, status badges, module tabs, menus."""

from __future__ import annotations

import logging
from tkinter import messagebox

import customtkinter as ctk

from diamante import APP_NAME, TAGLINE, TRADEMARK_NOTICE, __version__
from diamante.core import paths, secrets
from diamante.core.connection import ConnectionReport, check_connection
from diamante.core.errors import ConfigError
from diamante.core.i18n import set_language, t
from diamante.core.profiles import Profile, ProfileStore
from diamante.core.redact import install_log_redaction
from diamante.core.settings import AppSettings, load_settings, save_settings
from diamante.core.tls import is_insecure
from diamante.gui import themes
from diamante.gui.about import DIAMOND_GLYPH, AboutDialog, SettingsDialog
from diamante.gui.profile_editor import ProfilesDialog
from diamante.gui.util import run_in_background, set_window_icon
from diamante.gui.wizard import open_first_run_wizard
from diamante.modules import enabled_for, load_builtin_modules

log = logging.getLogger("diamante.gui")


class DiamanteApp(ctk.CTk):
    def __init__(self) -> None:
        load_builtin_modules()
        self.settings: AppSettings = load_settings()
        set_language(self.settings.language)
        themes.apply_theme(self.settings.theme)
        super().__init__()
        self.title(f"{APP_NAME} {__version__}")
        self.geometry("1000x640")
        self.minsize(820, 520)
        set_window_icon(self)
        self.store_error: str | None = None
        try:
            self.store = ProfileStore()
        except ConfigError as exc:
            # Keep the unreadable file untouched; new profiles go to a separate file.
            self.store_error = str(exc)
            self.store = ProfileStore(
                paths.config_dir() / "profiles.recovered.json", autoload=False
            )
        self.current: Profile | None = self._initial_profile()
        self._build()
        if self.store_error:
            self.after(200, lambda: messagebox.showerror(t("dialog.error"), self.store_error))
        elif not self.store.all():
            self.after(300, self._open_wizard)

    # -- state -----------------------------------------------------------
    def _initial_profile(self) -> Profile | None:
        profiles = self.store.all()
        if not profiles:
            return None
        if self.settings.last_profile_id:
            try:
                return self.store.get(self.settings.last_profile_id)
            except ConfigError:
                pass
        return profiles[0]

    # -- layout ------------------------------------------------------------
    def _build(self) -> None:
        self.configure(fg_color=themes.root_background())
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self, corner_radius=0)
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(3, weight=1)
        ctk.CTkLabel(
            top, text=f"{DIAMOND_GLYPH} {APP_NAME}", font=ctk.CTkFont(size=20, weight="bold")
        ).grid(row=0, column=0, padx=12, pady=10)
        names = [p.name for p in self.store.all()] or [t("main.no_profile")]
        self.profile_var = ctk.StringVar(value=self.current.name if self.current else names[0])
        self.profile_menu = ctk.CTkOptionMenu(
            top, values=names, variable=self.profile_var, command=self._select_profile, width=200
        )
        self.profile_menu.grid(row=0, column=1, padx=6)
        self.test_btn = ctk.CTkButton(
            top, text=t("menu.test_connection"), command=self._test_current
        )
        self.test_btn.grid(row=0, column=2, padx=6)
        self.badges = ctk.CTkFrame(top, fg_color="transparent")
        self.badges.grid(row=0, column=3, sticky="w", padx=6)
        for col, (key, cmd) in enumerate(
            (
                ("menu.profiles", self._open_profiles),
                ("menu.settings", self._open_settings),
                ("menu.about", lambda: AboutDialog(self)),
            ),
            start=4,
        ):
            ctk.CTkButton(top, text=t(key), width=90, command=cmd).grid(row=0, column=col, padx=4)

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=12, pady=(8, 4))
        home = self.tabs.add(t("main.home_tab"))
        home.grid_columnconfigure(0, weight=1)
        home.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(home, text=TAGLINE, font=ctk.CTkFont(size=16, slant="italic")).grid(
            row=0, column=0, pady=(12, 4)
        )
        ctk.CTkLabel(home, text=t("main.welcome"), wraplength=700, justify="left").grid(
            row=1, column=0, padx=12, pady=4
        )
        self.log_box = ctk.CTkTextbox(home, height=200)
        self.log_box.grid(row=2, column=0, sticky="nsew", padx=12, pady=8)
        self.log_box.configure(state="disabled")
        self._build_module_tabs()

        bottom = ctk.CTkFrame(self, corner_radius=0)
        bottom.grid(row=2, column=0, sticky="ew")
        bottom.grid_columnconfigure(0, weight=1)
        self.status = ctk.CTkLabel(bottom, text=t("status.ready"), anchor="w")
        self.status.grid(row=0, column=0, sticky="ew", padx=12, pady=4)
        ctk.CTkLabel(bottom, text=TRADEMARK_NOTICE, font=ctk.CTkFont(size=10)).grid(
            row=0, column=1, padx=12
        )
        self._refresh_badges()

    def _build_module_tabs(self) -> None:
        if self.current is None:
            return
        for module in enabled_for(self.current.enabled_modules, is_admin=self.current.use_admin):
            frame = self.tabs.add(t(module.title_key))
            if module.gui_factory:
                module.gui_factory(frame, self)

    def _badge(self, text: str, color: str) -> None:
        ctk.CTkLabel(
            self.badges,
            text=f" {text} ",
            fg_color=color,
            text_color=themes.ON_BADGE,
            corner_radius=6,
            font=ctk.CTkFont(weight="bold"),
        ).pack(side="left", padx=3)

    def _refresh_badges(self) -> None:
        for child in self.badges.winfo_children():
            child.destroy()
        p = self.current
        state = "normal" if p else "disabled"
        self.test_btn.configure(state=state)
        if p is None:
            return
        if is_insecure(p.tls_mode):
            self._badge(t("tls.insecure_badge"), themes.DANGER)
        if p.write_mode_enabled:
            self._badge(t("main.write_mode"), themes.WARNING)
        else:
            self._badge(t("main.read_only"), themes.OK)

    def _rebuild(self) -> None:
        for child in self.winfo_children():
            child.destroy()
        self._build()

    def log_line(self, line: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", line + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # -- actions ---------------------------------------------------------
    def _select_profile(self, name: str) -> None:
        try:
            profile = self.store.get(name)
        except ConfigError:
            return
        self.current = profile
        self.settings.last_profile_id = profile.id
        if (profile.language, profile.theme) != (self.settings.language, self.settings.theme):
            self._apply_prefs(profile.language, profile.theme, save_to_profile=False)
            return
        save_settings(self.settings)
        self._rebuild()

    def _apply_prefs(self, language: str, theme: str, *, save_to_profile: bool = True) -> None:
        self.settings.language = language
        self.settings.theme = theme
        save_settings(self.settings)
        if save_to_profile and self.current is not None:
            self.current = self.store.update(
                self.current.model_copy(update={"language": language, "theme": theme})
            )
        set_language(language)
        themes.apply_theme(theme)
        self._rebuild()

    def _profiles_changed(self, profile: Profile | None) -> None:
        if profile is not None:
            self.current = profile
            self.settings.last_profile_id = profile.id
            save_settings(self.settings)
        elif self.current is not None:
            try:
                self.current = self.store.get(self.current.id)
            except ConfigError:
                self.current = self._initial_profile()
        else:
            self.current = self._initial_profile()
        self._rebuild()

    def _open_wizard(self) -> None:
        open_first_run_wizard(self, self.store, self._profiles_changed)

    def _open_profiles(self) -> None:
        ProfilesDialog(self, self.store, self._profiles_changed)

    def _open_settings(self) -> None:
        SettingsDialog(self, self.settings.language, self.settings.theme, self._apply_prefs)

    def _test_current(self) -> None:
        profile = self.current
        if profile is None:
            return
        self.test_btn.configure(state="disabled")
        self.status.configure(text=t("conn.testing"))

        def work() -> ConnectionReport:
            return check_connection(profile, lambda: secrets.require_password(profile.id))

        def done(report: ConnectionReport | None, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            self.test_btn.configure(state="normal")
            if error is not None or report is None:
                text = t("conn.err.server", detail=str(error))
            elif report.ok:
                text = t("conn.ok", version=report.version or "?", mode=report.mode)
            else:
                text = t(f"conn.err.{report.error_kind}", detail=report.message)
            self.status.configure(text=text)
            self.log_line(f"[{profile.name}] {text}")

        run_in_background(self, work, done)


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    install_log_redaction()
    app = DiamanteApp()
    app.mainloop()


if __name__ == "__main__":
    main()
