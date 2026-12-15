"""Watcher page (Qt): start/stop a watch and follow its events.

The watcher runs in a worker thread; its events go through a queue that a timer on the
GUI thread drains. Stopping takes effect at the next wake-up (at most about a minute).
"""

from __future__ import annotations

import queue
from pathlib import Path
from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
)

from diamante.core import secrets
from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.mailbox import access, default_export_folder
from diamante.modules.watcher.engine import Watcher
from diamante.modules.watcher.rules import RULES
from diamante.modules.watcher.setup import WatchSpec, build_watcher
from diamante.qt import confirm
from diamante.qt.page import ModulePage
from diamante.qt.widgets import Badge, ReadOnlyText, StatusLabel, add_row
from diamante.qt.worker import run_in_background

POLL_MS = 250
MAX_LOG_LINES = 2000


class WatcherPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "watch.title")
        self.events: queue.Queue[str] = queue.Queue()
        self.watcher: Watcher | None = None
        self.running = False
        self.stop_requested = False
        self.delegated = bool(self.profile and self.profile.use_admin)

        box = QGroupBox(t("watch.settings"))
        form = QFormLayout(box)
        self.account = QLineEdit()
        self.account.setPlaceholderText("user@example.org")
        if self.profile and not self.delegated:
            self.account.setText(self.profile.username)
            self.account.setEnabled(False)
        add_row(form, t("mbx.account"), self.account)
        self.folder = QLineEdit("/Inbox")
        add_row(form, t("watch.folder"), self.folder)
        out_row = QHBoxLayout()
        self.output = QLineEdit(str(default_export_folder() / "watcher"))
        out_row.addWidget(self.output, 1)
        out_row.addWidget(self.button("watch.browse", self.browse, busy=False))
        self.output.setAccessibleName(t("watch.output").rstrip(":"))
        out_label = QLabel(t("watch.output"))
        out_label.setBuddy(self.output)
        form.addRow(out_label, out_row)
        rules_row = QHBoxLayout()
        self.rule_boxes: dict[str, QCheckBox] = {}
        for rule_id, rule in RULES.items():
            check = QCheckBox(t(rule.title_key))
            check.setChecked(rule_id == "log")
            rules_row.addWidget(check)
            self.rule_boxes[rule_id] = check
        rules_row.addStretch(1)
        form.addRow(t("watch.rules"), rules_row)
        self.root.addWidget(box)

        self.start_btn = self.button("watch.start", self.start_watch, busy=False)
        self.stop_btn = self.danger(self.button("watch.stop", self.stop, busy=False))
        # Start, Stop, the state and, when refused, why (short; full text in the tooltip)
        self.state_holder = QHBoxLayout()
        self.state_holder.setContentsMargins(0, 0, 0, 0)
        controls = QHBoxLayout()
        for widget in (self.start_btn, self.stop_btn):
            controls.addWidget(widget)
        controls.addLayout(self.state_holder)
        if self.delegated and not self.writable:
            hint = StatusLabel()
            hint.set("warning", t("mbx.read_only_short"))
            hint.setWordWrap(False)
            hint.setToolTip(t("mbx.read_only_hint"))
            hint.setAccessibleDescription(t("mbx.read_only_hint"))
            controls.addWidget(hint)
            self.write_hint = hint
        controls.addStretch(1)
        self.root.addLayout(controls)
        self.log_view = ReadOnlyText()
        self.log_view.setAccessibleName(t("watch.events"))
        self.log_view.setMaximumBlockCount(MAX_LOG_LINES)
        self.log_view.setPlaceholderText(t("watch.hint"))  # how to start, not an event
        self.root.addWidget(self.log_view, 1)
        self.root.addWidget(self.status)
        self.badge: Badge | None = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.drain)
        self.timer.start(POLL_MS)
        self.update_buttons()

    # -- helpers -----------------------------------------------------------------
    def update_buttons(self) -> None:
        self.start_btn.setEnabled(not self.running)
        self.stop_btn.setEnabled(self.running)
        if self.badge is not None:
            self.badge.deleteLater()
        self.badge = Badge(
            "ok" if self.running else "warning",
            t("watch.state_running") if self.running else t("watch.state_stopped"),
        )
        self.state_holder.insertWidget(0, self.badge)

    def browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, t("watch.output"), self.output.text())
        if chosen:
            self.output.setText(chosen)

    def append(self, line: str) -> None:
        self.log_view.append_line(line)

    def drain(self) -> None:
        while True:
            try:
                self.append(self.events.get_nowait())
            except queue.Empty:
                break

    def spec(self) -> WatchSpec | None:
        rules = tuple(r for r, box in self.rule_boxes.items() if box.isChecked())
        account = self.account.text().strip() or None
        folder = self.folder.text().strip() or "/Inbox"
        output = self.output.text().strip()
        if not rules:
            self.status.set("warning", t("watch.no_rules"))
            return None
        if not output:
            self.status.set("warning", t("watch.no_output"))
            return None
        if self.delegated and not account:
            self.status.set("warning", t("mbx.account_needed"))
            return None
        return WatchSpec(account if self.delegated else None, folder, rules, Path(output))

    # -- start / stop ------------------------------------------------------------
    def start_watch(self) -> None:
        if self.running or self.profile is None:
            return
        spec = self.spec()
        if spec is None:
            return
        profile = self.profile
        if self.delegated:
            if not profile.write_mode_enabled:
                self.status.set("warning", t("mbx.write_mode_needed", name=profile.name))
                return
            change = access.access_change(spec.account or "", spec.purpose())
            if not confirm.ask_confirmation(self, change, dry_run=False):
                return
        self.running = True
        self.stop_requested = False
        self.update_buttons()
        self.status.set("busy", t("watch.running"))

        def work() -> None:
            client = SoapClient(profile, lambda: secrets.require_password(profile.id))
            with client:
                client.login()
                watcher = build_watcher(client, profile, spec, on_event=self.events.put)
                self.watcher = watcher
                if self.stop_requested:  # Stop pressed while the mailbox was opening
                    watcher.stop()
                try:
                    watcher.run()
                finally:
                    if watcher.session is not client:
                        watcher.session.close()

        run_in_background(self, work, self.finished)

    def stop(self) -> None:
        self.stop_requested = True
        self.status.set("busy", t("watch.stopping"))
        if self.watcher is not None:
            self.watcher.stop()

    def finished(self, _result: Any, error: BaseException | None) -> None:
        self.running = False
        self.watcher = None
        self.drain()
        self.update_buttons()
        if error is not None:
            self.status.set("danger", t("queue.error", detail=str(redact(str(error)))))
        else:
            self.status.set("info", t("watch.stopped"))

    def shutdown(self) -> None:
        """The window closes or is rebuilt: stop the watch (at its next wake-up)."""
        self.stop_requested = True
        if self.watcher is not None:
            self.watcher.stop()
