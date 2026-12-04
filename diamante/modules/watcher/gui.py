"""Watcher tab (CustomTkinter): start/stop a watch and follow its events.

The watcher runs in a worker thread; its events go through a queue that the Tk thread
polls. Stopping takes effect at the next wake-up (at most about a minute).
"""

from __future__ import annotations

import queue
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.gui import themes
from diamante.gui.confirm import ask_confirmation
from diamante.gui.util import run_in_background
from diamante.modules.mailbox import access, default_export_folder
from diamante.modules.watcher.engine import Watcher
from diamante.modules.watcher.rules import RULES
from diamante.modules.watcher.setup import WatchSpec, build_watcher

POLL_MS = 250
MAX_LOG_LINES = 2000


class WatcherTab(ctk.CTkFrame):
    def __init__(self, master: Any, app: Any) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.profile = app.current
        self.events: queue.Queue[str] = queue.Queue()
        self.watcher: Watcher | None = None
        self._running = False
        self._stop_requested = False
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.delegated = bool(self.profile and self.profile.use_admin)

        form = ctk.CTkFrame(self, fg_color="transparent")
        form.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(form, text=t("mbx.account")).grid(row=0, column=0, sticky="w")
        self.account = ctk.CTkEntry(form, width=280, placeholder_text="user@example.org")
        self.account.grid(row=0, column=1, sticky="w", padx=6)
        if self.profile and not self.delegated:
            self.account.insert(0, self.profile.username)
            self.account.configure(state="disabled")
        ctk.CTkLabel(form, text=t("watch.folder")).grid(row=0, column=2, sticky="w", padx=(12, 0))
        self.folder = ctk.CTkEntry(form, width=160)
        self.folder.insert(0, "/Inbox")
        self.folder.grid(row=0, column=3, sticky="w", padx=6)

        ctk.CTkLabel(form, text=t("watch.output")).grid(row=1, column=0, sticky="w", pady=6)
        self.output = ctk.CTkEntry(form, width=420)
        self.output.insert(0, str(default_export_folder() / "watcher"))
        self.output.grid(row=1, column=1, columnspan=3, sticky="w", padx=6)
        ctk.CTkButton(form, text="...", width=36, command=self._browse).grid(row=1, column=4)

        self.rule_vars: dict[str, ctk.BooleanVar] = {}
        rules_row = ctk.CTkFrame(form, fg_color="transparent")
        rules_row.grid(row=2, column=0, columnspan=5, sticky="w")
        for rule_id, rule in RULES.items():
            var = ctk.BooleanVar(value=rule_id == "log")
            ctk.CTkCheckBox(rules_row, text=t(rule.title_key), variable=var).pack(
                side="left", padx=(0, 12)
            )
            self.rule_vars[rule_id] = var

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.start_btn = ctk.CTkButton(bar, text=t("watch.start"), command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = ctk.CTkButton(
            bar, text=t("watch.stop"), command=self.stop, fg_color=themes.DANGER
        )
        self.stop_btn.pack(side="left", padx=6)
        self.status = ctk.CTkLabel(bar, text="")
        self.status.pack(side="left", padx=8)
        if self.delegated and not (self.profile and self.profile.write_mode_enabled):
            self.status.configure(text=t("mbx.read_only_hint"), text_color=themes.WARNING)

        self.log = ctk.CTkTextbox(self, wrap="none")
        self.log.grid(row=2, column=0, sticky="nsew")
        self.log.insert("end", t("watch.hint") + "\n")
        self.log.configure(state="disabled")
        self._update_buttons()
        self.after(POLL_MS, self._drain)

    # -- helpers ---------------------------------------------------------------------
    def _update_buttons(self) -> None:
        self.start_btn.configure(state="disabled" if self._running else "normal")
        self.stop_btn.configure(state="normal" if self._running else "disabled")

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(parent=self)
        if chosen:
            self.output.delete(0, "end")
            self.output.insert(0, chosen)

    def append(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > MAX_LOG_LINES:
            self.log.delete("1.0", f"{lines - MAX_LOG_LINES}.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _drain(self) -> None:
        if not self.winfo_exists():
            return
        while True:
            try:
                self.append(self.events.get_nowait())
            except queue.Empty:
                break
        self.after(POLL_MS, self._drain)

    def spec(self) -> WatchSpec | None:
        rules = tuple(r for r, var in self.rule_vars.items() if var.get())
        account = self.account.get().strip() or None
        folder = self.folder.get().strip() or "/Inbox"
        output = self.output.get().strip()
        if not rules:
            self.status.configure(text=t("watch.no_rules"))
            return None
        if not output:
            self.status.configure(text=t("watch.no_output"))
            return None
        if self.delegated and not account:
            self.status.configure(text=t("mbx.account_needed"))
            return None
        return WatchSpec(account if self.delegated else None, folder, rules, Path(output))

    # -- start / stop ------------------------------------------------------------------
    def start(self) -> None:
        if self._running or self.profile is None:
            return
        spec = self.spec()
        if spec is None:
            return
        profile = self.profile
        if self.delegated:
            if not profile.write_mode_enabled:
                self.status.configure(text=t("mbx.write_mode_needed", name=profile.name))
                return
            change = access.access_change(spec.account or "", spec.purpose())
            if not ask_confirmation(self, change, dry_run=False):
                return
        self._running = True
        self._stop_requested = False
        self._update_buttons()
        self.status.configure(text=t("watch.running"), text_color=("gray10", "gray90"))

        def work() -> None:
            client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            with client:
                client.login()
                watcher = build_watcher(client, profile, spec, on_event=self.events.put)
                self.watcher = watcher
                if self._stop_requested:  # Stop pressed while the mailbox was opening
                    watcher.stop()
                try:
                    watcher.run()
                finally:
                    if watcher.session is not client:
                        watcher.session.close()

        run_in_background(self, work, self._finished)

    def stop(self) -> None:
        self._stop_requested = True
        self.status.configure(text=t("watch.stopping"))
        if self.watcher is not None:
            self.watcher.stop()

    def _finished(self, _result: Any, error: BaseException | None) -> None:
        if not self.winfo_exists():
            return
        self._running = False
        self.watcher = None
        self._update_buttons()
        if error is not None:
            self.status.configure(text=t("queue.error", detail=str(redact(str(error)))))
        else:
            self.status.configure(text=t("watch.stopped"))

    def destroy(self) -> None:
        if self.watcher is not None:
            self.watcher.stop()
        super().destroy()
