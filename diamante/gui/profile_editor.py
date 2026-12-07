"""Profile form, profile dialog (also used by the first-run wizard), profiles manager."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from pydantic import ValidationError

from diamante.core import secrets
from diamante.core.connection import ConnectionReport, check_connection
from diamante.core.errors import ConfigError
from diamante.core.i18n import t
from diamante.core.profiles import (
    ALTERNATIVE_ADMIN_PORT,
    LANGUAGES,
    SUGGESTED_ADMIN_PORT,
    SUGGESTED_TIMEOUT,
    SUGGESTED_USER_PORT,
    THEMES,
    Profile,
    ProfileStore,
    Thresholds,
)
from diamante.core.tls import TlsMode
from diamante.gui import themes
from diamante.gui.dialog import Dialog
from diamante.gui.util import center_on, run_in_background, set_window_icon
from diamante.modules import all_modules


def _validation_message(exc: ValidationError) -> str:
    lines = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ())]
        label = t("form." + loc[-1]) if loc else "-"
        lines.append(f"{label}: {err.get('msg', '')}")
    return "\n".join(lines)


DOCTOR_DAYS = (
    "cert_warn_days",
    "cert_crit_days",
    "expiry_warn_days",
    "autoreply_days",
    "never_used_days",
    "admin_inactive_days",
    "forecast_warn_days",
    "forecast_crit_days",
)


class ProfileForm(ctk.CTkFrame):
    """Editable form for a :class:`Profile` plus its password (kept only in memory)."""

    def __init__(self, master: ctk.CTkBaseClass, profile: Profile | None = None) -> None:
        super().__init__(master)
        self._profile = profile
        self._tls_labels = {m: t(f"tls.{m.value}") for m in TlsMode}
        self._lang_labels = {code: t(f"lang.{code}") for code in LANGUAGES}
        self._theme_labels = {code: t(f"theme.{code}") for code in THEMES}
        self.grid_columnconfigure(1, weight=1)
        self._row = 0

        self.name = self._entry("form.name")
        self.host = self._entry("form.host", placeholder="mail.example.org")
        self.username = self._entry("form.username", placeholder="admin@example.org")
        self.password = self._entry("form.password", show="•")
        self.use_admin = ctk.BooleanVar(value=True)
        self._add(
            "form.use_admin",
            ctk.CTkSwitch(self, text="", variable=self.use_admin, onvalue=True, offvalue=False),
        )
        self.user_port = self._entry("form.user_port")
        self.admin_port = self._entry("form.admin_port")
        self._hint(t("form.admin_port_hint", alt=ALTERNATIVE_ADMIN_PORT))

        self.tls_mode = ctk.StringVar(value=self._tls_labels[TlsMode.VERIFY])
        self._add(
            "form.tls_mode",
            ctk.CTkOptionMenu(
                self,
                values=list(self._tls_labels.values()),
                variable=self.tls_mode,
                command=lambda _v: self._tls_changed(),
            ),
        )
        self.ca_bundle = self._path_entry("form.ca_bundle_path", directory=False)
        self.tls_warning = ctk.CTkLabel(
            self,
            text=t("tls.insecure_warning"),
            text_color=themes.DANGER,
            wraplength=420,
            justify="left",
        )
        self.tls_warning.grid(row=self._row, column=1, sticky="w", padx=6)
        self._row += 1

        self.timeout = self._entry("form.timeout")
        self.write_mode = ctk.BooleanVar(value=False)
        self._add(
            "form.write_mode",
            ctk.CTkSwitch(self, text="", variable=self.write_mode, onvalue=True, offvalue=False),
        )
        self._hint(t("form.write_mode_hint"))
        self.report_folder = self._path_entry("form.report_output_folder", directory=True)
        self.language = ctk.StringVar(value=self._lang_labels["it"])
        self._add(
            "form.language",
            ctk.CTkOptionMenu(
                self, values=list(self._lang_labels.values()), variable=self.language
            ),
        )
        self.theme = ctk.StringVar(value=self._theme_labels["dark"])
        self._add(
            "form.theme",
            ctk.CTkOptionMenu(self, values=list(self._theme_labels.values()), variable=self.theme),
        )

        # Feature modules shown as tabs (admin-only modules need an admin profile).
        self.module_vars: dict[str, ctk.BooleanVar] = {}
        default_modules = Profile.model_fields["enabled_modules"].default_factory()
        for module in all_modules():
            var = ctk.BooleanVar(value=module.id in default_modules)
            self.module_vars[module.id] = var
            self._add(
                "form.module",
                ctk.CTkCheckBox(
                    self, text=t(module.title_key), variable=var, onvalue=True, offvalue=False
                ),
            )

        # Monitoring thresholds
        self.quota_warn = self._entry("form.quota_warn_pct")
        self.quota_crit = self._entry("form.quota_crit_pct")
        self.queue_warn = self._entry("form.queue_warn")
        self.queue_crit = self._entry("form.queue_crit")
        # Doctor: days, and the DKIM selectors to check
        self.doctor_days = {key: self._entry(f"form.{key}") for key in DOCTOR_DAYS}
        self.dkim = self._entry("form.dkim_selectors")
        self.history_days = self._entry("form.history_days")
        if profile is None:
            self.user_port.insert(0, str(SUGGESTED_USER_PORT))
            self.admin_port.insert(0, str(SUGGESTED_ADMIN_PORT))
            self.timeout.insert(0, str(int(SUGGESTED_TIMEOUT)))
            self._load_thresholds(Thresholds())
            self.history_days.insert(0, str(Profile.model_fields["history_days"].default))
        else:
            self._load(profile)
            self.password.configure(placeholder_text=t("form.password_keep_hint"))
        self._tls_changed()

    # -- layout helpers ------------------------------------------------------
    def _add(self, label_key: str, widget: ctk.CTkBaseClass) -> ctk.CTkBaseClass:
        ctk.CTkLabel(self, text=t(label_key)).grid(
            row=self._row, column=0, sticky="w", padx=8, pady=4
        )
        widget.grid(row=self._row, column=1, sticky="ew", padx=6, pady=4)
        self._row += 1
        return widget

    def _entry(self, label_key: str, *, placeholder: str = "", show: str = "") -> ctk.CTkEntry:
        entry = ctk.CTkEntry(self, placeholder_text=placeholder, show=show, width=320)
        self._add(label_key, entry)
        return entry

    def _hint(self, text: str) -> None:
        ctk.CTkLabel(
            self, text=text, font=ctk.CTkFont(size=11), wraplength=420, justify="left"
        ).grid(row=self._row, column=1, sticky="w", padx=6)
        self._row += 1

    def _path_entry(self, label_key: str, *, directory: bool) -> ctk.CTkEntry:
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        entry = ctk.CTkEntry(frame)
        entry.grid(row=0, column=0, sticky="ew")

        def browse() -> None:
            chosen = (
                filedialog.askdirectory()
                if directory
                else filedialog.askopenfilename(
                    filetypes=[("PEM / CRT", "*.pem *.crt *.cer"), ("*", "*")]
                )
            )
            if chosen:
                entry.delete(0, "end")
                entry.insert(0, chosen)

        ctk.CTkButton(frame, text=t("dialog.browse"), width=80, command=browse).grid(
            row=0, column=1, padx=(6, 0)
        )
        self._add(label_key, frame)
        return entry

    def _tls_changed(self) -> None:
        mode = self._tls_mode()
        state = "normal" if mode is TlsMode.CA_BUNDLE else "disabled"
        self.ca_bundle.configure(state=state)
        if mode is TlsMode.INSECURE:
            self.tls_warning.grid()
        else:
            self.tls_warning.grid_remove()

    def _tls_mode(self) -> TlsMode:
        label = self.tls_mode.get()
        return next(m for m, lab in self._tls_labels.items() if lab == label)

    @staticmethod
    def _set(entry: ctk.CTkEntry, value: object) -> None:
        entry.delete(0, "end")
        if value is not None:
            entry.insert(0, str(value))

    def _load(self, p: Profile) -> None:
        self._set(self.name, p.name)
        self._set(self.host, p.host)
        self._set(self.username, p.username)
        self.use_admin.set(p.use_admin)
        self._set(self.user_port, p.user_port)
        self._set(self.admin_port, p.admin_port)
        self.tls_mode.set(self._tls_labels[p.tls_mode])
        self._set(self.ca_bundle, p.ca_bundle_path)
        self._set(self.timeout, p.timeout)
        self.write_mode.set(p.write_mode_enabled)
        self._set(self.report_folder, p.report_output_folder)
        self.language.set(self._lang_labels.get(p.language, self._lang_labels["it"]))
        self.theme.set(self._theme_labels.get(p.theme, self._theme_labels["dark"]))
        for module_id, var in self.module_vars.items():
            var.set(module_id in p.enabled_modules)
        self._load_thresholds(p.thresholds)
        self._set(self.dkim, ", ".join(p.dkim_selectors))
        self._set(self.history_days, p.history_days)

    def _load_thresholds(self, th: Thresholds) -> None:
        self._set(self.quota_warn, f"{th.quota_warn_pct:g}")
        self._set(self.quota_crit, f"{th.quota_crit_pct:g}")
        self._set(self.queue_warn, th.queue_warn)
        self._set(self.queue_crit, th.queue_crit)
        for key, entry in self.doctor_days.items():
            self._set(entry, getattr(th, key))

    # -- values ----------------------------------------------------------
    def build_profile(self) -> Profile:
        """Return a validated Profile; raises ValueError with a user-facing message."""

        def as_int(entry: ctk.CTkEntry, key: str) -> int:
            try:
                return int(entry.get().strip())
            except ValueError:
                raise ValueError(f"{t(key)}: {t('form.invalid_number')}") from None

        def as_float(entry: ctk.CTkEntry, key: str) -> float:
            try:
                return float(entry.get().strip().replace(",", "."))
            except ValueError:
                raise ValueError(f"{t(key)}: {t('form.invalid_number')}") from None

        timeout = as_float(self.timeout, "form.timeout")
        thresholds = {
            "quota_warn_pct": as_float(self.quota_warn, "form.quota_warn_pct"),
            "quota_crit_pct": as_float(self.quota_crit, "form.quota_crit_pct"),
            "queue_warn": as_int(self.queue_warn, "form.queue_warn"),
            "queue_crit": as_int(self.queue_crit, "form.queue_crit"),
        }
        for key, entry in self.doctor_days.items():
            thresholds[key] = as_int(entry, f"form.{key}")
        enabled = [m for m, var in self.module_vars.items() if var.get()]
        if self._profile is not None:  # keep ids of modules not shipped in this version
            known = set(self.module_vars)
            enabled += [m for m in self._profile.enabled_modules if m not in known]
        lang = next(c for c, lab in self._lang_labels.items() if lab == self.language.get())
        theme = next(c for c, lab in self._theme_labels.items() if lab == self.theme.get())
        data = {
            "name": self.name.get(),
            "host": self.host.get(),
            "username": self.username.get(),
            "use_admin": bool(self.use_admin.get()),
            "user_port": as_int(self.user_port, "form.user_port"),
            "admin_port": as_int(self.admin_port, "form.admin_port"),
            "tls_mode": self._tls_mode(),
            "ca_bundle_path": self.ca_bundle.get().strip() or None,
            "timeout": timeout,
            "write_mode_enabled": bool(self.write_mode.get()),
            "report_output_folder": self.report_folder.get().strip() or None,
            "language": lang,
            "theme": theme,
            "enabled_modules": enabled,
            "thresholds": thresholds,
            "dkim_selectors": [s.strip() for s in self.dkim.get().split(",") if s.strip()],
            "history_days": as_int(self.history_days, "form.history_days"),
        }
        try:
            if self._profile is not None:
                return Profile.model_validate({**self._profile.model_dump(), **data})
            return Profile(**data)
        except ValidationError as exc:
            raise ValueError(_validation_message(exc)) from None

    def entered_password(self) -> str:
        return self.password.get()

    def snapshot(self) -> tuple:
        """Connection-relevant values: a change after a passed test requires a new test."""
        entries = (
            self.name,
            self.host,
            self.username,
            self.password,
            self.user_port,
            self.admin_port,
            self.ca_bundle,
            self.timeout,
        )
        return (*(w.get() for w in entries), self.use_admin.get(), self.tls_mode.get())


class ProfileDialog(Dialog):
    """Create or edit a profile. With ``require_test`` (wizard) saving needs a passed test."""

    def __init__(
        self,
        master: ctk.CTk,
        store: ProfileStore,
        *,
        profile: Profile | None = None,
        require_test: bool = False,
        intro: str | None = None,
        on_saved: Callable[[Profile], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.store = store
        self.profile = profile
        self.require_test = require_test
        self.on_saved = on_saved
        self._tested: tuple | None = None
        title_key = (
            "dialog.wizard_title"
            if require_test
            else ("dialog.edit_profile" if profile else "dialog.new_profile")
        )
        self.title(t(title_key))
        set_window_icon(self)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        if intro:
            ctk.CTkLabel(self, text=intro, wraplength=560, justify="left").grid(
                row=0, column=0, sticky="ew", padx=12, pady=(12, 4)
            )
        scroll = ctk.CTkScrollableFrame(self, width=600, height=460)
        scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=6)
        scroll.grid_columnconfigure(0, weight=1)
        self.form = ProfileForm(scroll, profile)
        self.form.grid(row=0, column=0, sticky="ew")

        self.result = ctk.CTkLabel(self, text="", wraplength=560, justify="left")
        self.result.grid(row=2, column=0, sticky="ew", padx=12)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=3, column=0, sticky="e", padx=12, pady=12)
        self.test_btn = ctk.CTkButton(buttons, text=t("menu.test_connection"), command=self._test)
        self.test_btn.pack(side="left", padx=4)
        ctk.CTkButton(buttons, text=t("dialog.save"), command=self._save).pack(side="left", padx=4)
        ctk.CTkButton(buttons, text=t("dialog.cancel"), command=self.destroy).pack(
            side="left", padx=4
        )
        center_on(self, master)
        self.transient(master)
        self.after(100, self.grab_set)

    def _password_provider(self, profile: Profile) -> Callable[[], str]:
        """Build the provider on the Tk thread: the worker must not touch widgets."""
        entered = self.form.entered_password()
        is_existing = self.profile is not None
        missing = t("form.password_required")

        def provider() -> str:
            if entered:
                return entered
            if is_existing:
                return secrets.require_password(profile.id)
            raise ConfigError(missing)

        return provider

    def _test(self) -> None:
        try:
            profile = self.form.build_profile()
        except ValueError as exc:
            self._show(str(exc), ok=False)
            return
        snapshot = self.form.snapshot()
        provider = self._password_provider(profile)
        self.test_btn.configure(state="disabled")
        self._show(t("conn.testing"), ok=None)

        def work() -> ConnectionReport:
            return check_connection(profile, provider)

        def done(report: ConnectionReport | None, error: BaseException | None) -> None:
            if not self.winfo_exists():
                return
            self.test_btn.configure(state="normal")
            if error is not None or report is None:
                self._show(t("conn.err.server", detail=str(error)), ok=False)
                return
            if report.ok:
                self._tested = snapshot
                self._show(t("conn.ok", version=report.version or "?", mode=report.mode), ok=True)
            else:
                self._tested = None
                self._show(t(f"conn.err.{report.error_kind}", detail=report.message), ok=False)

        run_in_background(self, work, done)

    def _show(self, text: str, ok: bool | None) -> None:
        color = {True: themes.OK, False: themes.DANGER}.get(ok)  # None -> theme default
        if color:
            self.result.configure(text=text, text_color=color)
        else:
            self.result.configure(text=text)

    def _save(self) -> None:
        try:
            profile = self.form.build_profile()
        except ValueError as exc:
            self._show(str(exc), ok=False)
            return
        if self.require_test and self._tested != self.form.snapshot():
            self._show(t("dialog.must_test"), ok=False)
            return
        password = self.form.entered_password()
        if self.profile is None and not password:
            self._show(t("form.password_required"), ok=False)
            return
        try:
            if self.profile is None:
                self.store.add(profile)
            else:
                self.store.update(profile)
            if password:
                secrets.set_password(profile.id, password)
        except ConfigError as exc:
            self._show(str(exc), ok=False)
            return
        if self.on_saved:
            self.on_saved(profile)
        self.destroy()


class ProfilesDialog(Dialog):
    """List, create, edit, delete, import and export profiles."""

    def __init__(
        self, master: ctk.CTk, store: ProfileStore, on_change: Callable[[Profile | None], None]
    ) -> None:
        super().__init__(master)
        self.store = store
        self.on_change = on_change
        self.title(t("dialog.profiles_title"))
        set_window_icon(self)
        self.geometry("640x420")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.list_frame = ctk.CTkScrollableFrame(self)
        self.list_frame.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        self.list_frame.grid_columnconfigure(0, weight=1)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        ctk.CTkButton(bar, text=t("dialog.new"), command=self._new).pack(side="left", padx=4)
        ctk.CTkButton(bar, text=t("dialog.import"), command=self._import).pack(side="left", padx=4)
        ctk.CTkButton(bar, text=t("dialog.export"), command=self._export).pack(side="left", padx=4)
        ctk.CTkButton(bar, text=t("dialog.close"), command=self.destroy).pack(side="right", padx=4)
        self._refresh()
        center_on(self, master)
        self.transient(master)

    def _refresh(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()
        profiles = self.store.all()
        if not profiles:
            ctk.CTkLabel(self.list_frame, text=t("main.no_profile")).grid(row=0, column=0, pady=8)
        for i, p in enumerate(profiles):
            text = f"{p.name}  —  {p.username} @ {p.host}"
            ctk.CTkLabel(self.list_frame, text=text, anchor="w").grid(
                row=i, column=0, sticky="ew", padx=4, pady=2
            )
            ctk.CTkButton(
                self.list_frame, text=t("dialog.edit"), width=80, command=lambda p=p: self._edit(p)
            ).grid(row=i, column=1, padx=2)
            ctk.CTkButton(
                self.list_frame,
                text=t("dialog.delete"),
                width=80,
                fg_color=themes.DANGER,
                command=lambda p=p: self._delete(p),
            ).grid(row=i, column=2, padx=2)

    def _saved(self, profile: Profile | None) -> None:
        self._refresh()
        self.on_change(profile)

    def _new(self) -> None:
        ProfileDialog(self.master, self.store, on_saved=self._saved)

    def _edit(self, profile: Profile) -> None:
        ProfileDialog(self.master, self.store, profile=profile, on_saved=self._saved)

    def _delete(self, profile: Profile) -> None:
        if not messagebox.askyesno(
            t("dialog.delete"), t("dialog.confirm_delete", name=profile.name), parent=self
        ):
            return
        self.store.remove(profile.id)
        secrets.delete_password(profile.id)
        self._saved(None)

    def _import(self) -> None:
        src = filedialog.askopenfilename(parent=self, filetypes=[("JSON", "*.json")])
        if not src:
            return
        try:
            imported = self.store.import_from(Path(src))
        except ConfigError as exc:
            messagebox.showerror(t("dialog.error"), str(exc), parent=self)
            return
        messagebox.showinfo(
            t("dialog.import"),
            t("cli.imported", count=len(imported)) + "\n" + t("cli.imported_hint"),
            parent=self,
        )
        self._saved(None)

    def _export(self) -> None:
        dest = filedialog.asksaveasfilename(
            parent=self,
            defaultextension=".json",
            initialfile="diamante-profiles-export.json",
            filetypes=[("JSON", "*.json")],
        )
        if not dest:
            return
        try:
            count = self.store.export_to(Path(dest))
        except ConfigError as exc:
            messagebox.showerror(t("dialog.error"), str(exc), parent=self)
            return
        messagebox.showinfo(
            t("dialog.export"), t("cli.exported", count=count, path=dest), parent=self
        )
