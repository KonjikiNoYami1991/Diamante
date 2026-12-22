"""Profile form, profile dialog (also the first-run wizard), profiles manager."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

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
    role_fields,
)
from diamante.core.role import RoleReport, connection_text, role_summary
from diamante.core.tls import TlsMode
from diamante.modules import all_modules
from diamante.qt.dialogs import Dialog
from diamante.qt.widgets import StatusLabel, add_row, ask_yes_no, error, info, muted
from diamante.qt.worker import run_in_background

# integer thresholds shown as one line each (mostly days)
DAYS = (
    "cert_warn_days",
    "cert_crit_days",
    "expiry_warn_days",
    "autoreply_days",
    "never_used_days",
    "admin_inactive_days",
    "forecast_warn_days",
    "forecast_crit_days",
    "inactive_days",
    "lockout_warn",
    "lockout_crit",
    "domain_limit_warn_pct",
    "domain_limit_crit_pct",
)


def _validation_message(exc: ValidationError) -> str:
    lines = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ())]
        label = t("form." + loc[-1]) if loc else "-"
        lines.append(f"{label}: {err.get('msg', '')}")
    return "\n".join(lines)


class ProfileForm(QWidget):
    """Editable form for a :class:`Profile` plus its password (kept only in memory)."""

    def __init__(self, parent: QWidget | None = None, profile: Profile | None = None) -> None:
        super().__init__(parent)
        self._profile = profile
        form = QFormLayout(self)
        self.form = form

        def line(key: str, placeholder: str = "") -> QLineEdit:
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            add_row(form, t(key), edit)
            return edit

        self.name = line("form.name")
        self.host = line("form.host", "mail.example.org")
        self.username = line("form.username", "admin@example.org")
        self.password = line("form.password")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        # like FileZilla's "Ask for password": unticked, asked once and kept in memory
        self.save_password = QCheckBox(t("form.save_password"))
        self.save_password.setChecked(True)
        add_row(form, "", self.save_password)
        self.save_password.setAccessibleName(t("form.save_password"))
        form.addRow("", muted(t("form.save_password_hint")))
        # the role is found by "Test connection" (diamante.core.role), never ticked by hand
        self._role: dict = {"use_admin": True, "detected_role": None}
        self.role_label = QLabel()
        self.role_label.setWordWrap(True)
        self.role_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        add_row(form, t("form.role"), self.role_label)
        form.addRow("", muted(t("form.role_hint")))
        self._show_role()
        self.user_port = line("form.user_port")
        self.admin_port = line("form.admin_port")
        form.addRow("", muted(t("form.admin_port_hint", alt=ALTERNATIVE_ADMIN_PORT)))
        self.tls_mode = QComboBox()
        for mode in TlsMode:
            self.tls_mode.addItem(t(f"tls.{mode.value}"), mode.value)
        add_row(form, t("form.tls_mode"), self.tls_mode)
        self.ca_bundle = self._path_row("form.ca_bundle_path", directory=False)
        self.tls_warning = QLabel("✖ " + t("tls.insecure_warning"))
        self.tls_warning.setWordWrap(True)
        self.tls_warning.setProperty("role", "danger")
        form.addRow("", self.tls_warning)
        self.timeout = line("form.timeout")
        self.write_mode = QCheckBox()
        add_row(form, t("form.write_mode"), self.write_mode)
        form.addRow("", muted(t("form.write_mode_hint")))
        self.report_folder = self._path_row("form.report_output_folder", directory=True)
        self.language = QComboBox()
        for code in LANGUAGES:
            self.language.addItem(t(f"lang.{code}"), code)
        add_row(form, t("form.language"), self.language)
        self.theme = QComboBox()
        for code in THEMES:
            self.theme.addItem(t(f"theme.{code}"), code)
        add_row(form, t("form.theme"), self.theme)

        self.module_boxes: dict[str, QCheckBox] = {}
        default_modules = Profile.model_fields["enabled_modules"].default_factory()
        for module in all_modules():
            box = QCheckBox(t(module.title_key))
            box.setChecked(module.id in default_modules)
            self.module_boxes[module.id] = box
            add_row(form, t("form.module"), box)

        self.quota_warn = line("form.quota_warn_pct")
        self.quota_crit = line("form.quota_crit_pct")
        self.queue_warn = line("form.queue_warn")
        self.queue_crit = line("form.queue_crit")
        self.days = {key: line(f"form.{key}") for key in DAYS}
        self.dkim = line("form.dkim_selectors")
        self.dns_servers = line("form.dns_servers", t("doc.dns_servers_hint"))
        self.quota_api = line("form.quota_api_url", t("form.quota_api_hint"))
        self.history_days = line("form.history_days")
        if profile is None:
            self.user_port.setText(str(SUGGESTED_USER_PORT))
            self.admin_port.setText(str(SUGGESTED_ADMIN_PORT))
            self.timeout.setText(str(int(SUGGESTED_TIMEOUT)))
            self._load_thresholds(Thresholds())
            self.history_days.setText(str(Profile.model_fields["history_days"].default))
            self._select(self.language, "it")
            self._select(self.theme, "dark")
        else:
            self._load(profile)
            saved = secrets.is_saved(profile.id)
            self.save_password.setChecked(saved)
            if saved:
                hint = "form.password_keep_hint"
            elif secrets.session_password(profile.id):
                hint = "form.password_session_hint"
            else:
                hint = "form.password_ask_hint"
            self.password.setPlaceholderText(t(hint))
        self.tls_mode.currentIndexChanged.connect(self._tls_changed)
        self._tls_changed()

    def _path_row(self, key: str, *, directory: bool) -> QLineEdit:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit()
        row.addWidget(edit, 1)
        browse = QPushButton(t("dialog.browse"))

        def pick() -> None:
            chosen = (
                QFileDialog.getExistingDirectory(self)
                if directory
                else QFileDialog.getOpenFileName(
                    self, filter="PEM / CRT (*.pem *.crt *.cer);;* (*)"
                )[0]
            )
            if chosen:
                edit.setText(chosen)

        browse.clicked.connect(pick)
        browse.setAccessibleName(f"{t('dialog.browse')} {t(key)}")
        row.addWidget(browse)
        add_row(self.form, t(key), holder)
        edit.setAccessibleName(t(key))
        return edit

    @staticmethod
    def _select(combo: QComboBox, value: object) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(max(0, index))

    def _tls_mode(self) -> TlsMode:
        return TlsMode(self.tls_mode.currentData())

    def _tls_changed(self) -> None:
        mode = self._tls_mode()
        self.ca_bundle.setEnabled(mode is TlsMode.CA_BUNDLE)
        self.tls_warning.setVisible(mode is TlsMode.INSECURE)

    def _load(self, p: Profile) -> None:
        self.name.setText(p.name)
        self.host.setText(p.host)
        self.username.setText(p.username)
        self._role = {
            "use_admin": p.use_admin,
            "detected_role": p.detected_role,
            "role_checked_at": p.role_checked_at,
            "role_domains": list(p.role_domains),
            "role_all_domains": p.role_all_domains,
        }
        self._show_role()
        self.user_port.setText(str(p.user_port))
        self.admin_port.setText(str(p.admin_port))
        self._select(self.tls_mode, p.tls_mode.value)
        self.ca_bundle.setText(p.ca_bundle_path or "")
        self.timeout.setText(f"{p.timeout:g}")
        self.write_mode.setChecked(p.write_mode_enabled)
        self.report_folder.setText(p.report_output_folder or "")
        self._select(self.language, p.language)
        self._select(self.theme, p.theme)
        for module_id, box in self.module_boxes.items():
            box.setChecked(module_id in p.enabled_modules)
        self._load_thresholds(p.thresholds)
        self.dkim.setText(", ".join(p.dkim_selectors))
        self.dns_servers.setText(", ".join(p.dns_servers))
        self.quota_api.setText(p.quota_api_url or "")
        self.history_days.setText(str(p.history_days))

    def _load_thresholds(self, th: Thresholds) -> None:
        self.quota_warn.setText(f"{th.quota_warn_pct:g}")
        self.quota_crit.setText(f"{th.quota_crit_pct:g}")
        self.queue_warn.setText(str(th.queue_warn))
        self.queue_crit.setText(str(th.queue_crit))
        for key, edit in self.days.items():
            edit.setText(str(getattr(th, key)))

    def build_profile(self) -> Profile:
        """Return a validated Profile; raises ValueError with a user-facing message."""

        def as_int(edit: QLineEdit, key: str) -> int:
            try:
                return int(edit.text().strip())
            except ValueError:
                raise ValueError(f"{t(key)}: {t('form.invalid_number')}") from None

        def as_float(edit: QLineEdit, key: str) -> float:
            try:
                return float(edit.text().strip().replace(",", "."))
            except ValueError:
                raise ValueError(f"{t(key)}: {t('form.invalid_number')}") from None

        thresholds: dict[str, float | int] = {
            "quota_warn_pct": as_float(self.quota_warn, "form.quota_warn_pct"),
            "quota_crit_pct": as_float(self.quota_crit, "form.quota_crit_pct"),
            "queue_warn": as_int(self.queue_warn, "form.queue_warn"),
            "queue_crit": as_int(self.queue_crit, "form.queue_crit"),
        }
        for key, edit in self.days.items():
            thresholds[key] = as_int(edit, f"form.{key}")
        enabled = [m for m, box in self.module_boxes.items() if box.isChecked()]
        if self._profile is not None:  # keep ids of modules not shipped in this version
            enabled += [m for m in self._profile.enabled_modules if m not in self.module_boxes]
        data = {
            "name": self.name.text(),
            "host": self.host.text(),
            "username": self.username.text(),
            **self._role,
            "user_port": as_int(self.user_port, "form.user_port"),
            "admin_port": as_int(self.admin_port, "form.admin_port"),
            "tls_mode": self._tls_mode(),
            "ca_bundle_path": self.ca_bundle.text().strip() or None,
            "timeout": as_float(self.timeout, "form.timeout"),
            "write_mode_enabled": self.write_mode.isChecked(),
            "report_output_folder": self.report_folder.text().strip() or None,
            "language": self.language.currentData(),
            "theme": self.theme.currentData(),
            "enabled_modules": enabled,
            "thresholds": thresholds,
            "dkim_selectors": [s.strip() for s in self.dkim.text().split(",") if s.strip()],
            "dns_servers": [s.strip() for s in self.dns_servers.text().split(",") if s.strip()],
            "quota_api_url": self.quota_api.text().strip() or None,
            "history_days": as_int(self.history_days, "form.history_days"),
        }
        try:
            if self._profile is not None:
                return Profile.model_validate({**self._profile.model_dump(), **data})
            return Profile(**data)
        except ValidationError as exc:
            raise ValueError(_validation_message(exc)) from None

    def entered_password(self) -> str:
        return self.password.text()

    @property
    def saves_password(self) -> bool:
        return self.save_password.isChecked()

    def snapshot(self) -> tuple:
        """Connection-relevant values: a change after a passed test requires a new test."""
        edits = (
            self.name,
            self.host,
            self.username,
            self.password,
            self.user_port,
            self.admin_port,
            self.ca_bundle,
            self.timeout,
        )
        return (*(e.text() for e in edits), self._tls_mode())

    # -- role ------------------------------------------------------------------
    @property
    def use_admin(self) -> bool:
        return bool(self._role.get("use_admin", True))

    def set_role(self, found: RoleReport) -> None:
        """Apply a detected role (after "Test connection"); saved with the profile."""
        if not found.ok or found.role is None:
            return
        self._role = role_fields(found.role.value, found.domains, found.all_domains)
        self._show_role()

    def _show_role(self) -> None:
        self.role_label.setText(
            role_summary(
                self._role.get("detected_role"),
                self._role.get("role_checked_at"),
                self._role.get("role_domains") or [],
                all_domains=bool(self._role.get("role_all_domains")),
            )
        )


class ProfileDialog(Dialog):
    """Create or edit a profile. With ``require_test`` (wizard) saving needs a passed test."""

    def __init__(
        self,
        parent: QWidget | None,
        store: ProfileStore,
        *,
        profile: Profile | None = None,
        require_test: bool = False,
        intro: str | None = None,
        on_saved: Callable[[Profile], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.profile = profile
        self.require_test = require_test
        self.on_saved = on_saved
        self._tested: tuple | None = None
        key = (
            "dialog.wizard_title"
            if require_test
            else ("dialog.edit_profile" if profile else "dialog.new_profile")
        )
        self.setWindowTitle(t(key))
        self.resize(680, 640)
        layout = QVBoxLayout(self)
        if intro:
            label = QLabel(intro)
            label.setWordWrap(True)
            layout.addWidget(label)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.form = ProfileForm(None, profile)
        scroll.setWidget(self.form)
        layout.addWidget(scroll, 1)
        self.result_label = StatusLabel()
        layout.addWidget(self.result_label)
        bar = QHBoxLayout()
        bar.addStretch(1)
        self.test_btn = QPushButton(t("menu.test_connection"))
        self.test_btn.clicked.connect(self._test)
        save = QPushButton(t("dialog.save"))
        save.clicked.connect(self._save)
        cancel = QPushButton(t("dialog.cancel"))
        cancel.clicked.connect(self.reject)
        for button in (self.test_btn, save, cancel):
            bar.addWidget(button)
        layout.addLayout(bar)
        self.form.name.setFocus()

    def _password_provider(self, profile: Profile) -> Callable[[], str]:
        entered = self.form.entered_password()
        existing = self.profile is not None
        missing = t("form.password_required")

        def provider() -> str:
            if entered:
                return entered
            if existing:
                return secrets.require_password(profile.id)
            raise ConfigError(missing)

        return provider

    def _test(self) -> None:
        try:
            profile = self.form.build_profile()
        except ValueError as exc:
            self.result_label.set("danger", str(exc))
            return
        snapshot = self.form.snapshot()
        provider = self._password_provider(profile)
        self.test_btn.setEnabled(False)
        self.result_label.set("busy", t("conn.testing"))

        def done(report: ConnectionReport | None, err: BaseException | None) -> None:
            self.test_btn.setEnabled(True)
            if err is not None or report is None:
                self.result_label.set("danger", t("conn.err.server", detail=str(err)))
            elif report.ok:
                self._tested = snapshot
                if report.role is not None:
                    self.form.set_role(report.role)
                self.result_label.set("ok", connection_text(report))
            else:
                self._tested = None
                self.result_label.set(
                    "danger", t(f"conn.err.{report.error_kind}", detail=report.message)
                )

        run_in_background(self, lambda: check_connection(profile, provider, with_role=True), done)

    def _save(self) -> None:
        try:
            profile = self.form.build_profile()
        except ValueError as exc:
            self.result_label.set("danger", str(exc))
            return
        if self.require_test and self._tested != self.form.snapshot():
            self.result_label.set("danger", t("dialog.must_test"))
            return
        password = self.form.entered_password()
        if self.form.saves_password:
            # ticking the box saves the password typed this session, if there is one
            known = password or (
                self.profile is not None
                and (secrets.get_password(profile.id) or secrets.session_password(profile.id))
            )
            if not known:
                self.result_label.set("danger", t("form.password_required"))
                return
        try:
            if self.profile is None:
                self.store.add(profile)
            else:
                self.store.update(profile)
            self._store_password(profile.id, password)
        except ConfigError as exc:
            self.result_label.set("danger", str(exc))
            return
        self.accept()
        if self.on_saved:
            self.on_saved(profile)

    def _store_password(self, profile_id: str, typed: str) -> None:
        """Saved: in the OS keyring. Not saved: the keyring entry is deleted and the
        password (typed now, or the one saved until now) is kept for this session only."""
        if self.form.saves_password:
            value = typed or secrets.session_password(profile_id)
            if value:
                secrets.set_password(profile_id, value)
            secrets.forget_session(profile_id)
            return
        value = typed or secrets.get_password(profile_id)
        secrets.delete_password(profile_id)
        if value:
            secrets.remember_session(profile_id, value)


class ProfilesDialog(Dialog):
    """List, create, edit, delete, import and export profiles."""

    def __init__(
        self,
        parent: QWidget | None,
        store: ProfileStore,
        on_change: Callable[[Profile | None], None],
        *,
        active: Callable[[], str | None] | None = None,
        on_use: Callable[[str], None] | None = None,
        selected_id: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.on_change = on_change
        self._active = active or (lambda: None)
        self.on_use = on_use
        self._selected_id = selected_id or self._active()
        self.setWindowTitle(t("dialog.profiles_title"))
        self.resize(640, 420)
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setAccessibleName(t("dialog.profiles_title"))
        self.list.itemActivated.connect(lambda _i: self._edit())
        self.list.currentItemChanged.connect(lambda *_a: self._update_use())
        layout.addWidget(self.list, 1)
        bar = QHBoxLayout()
        self.use_btn = QPushButton(t("dialog.use_profile"))
        self.use_btn.clicked.connect(self._use)
        self.use_btn.setVisible(on_use is not None)
        bar.addWidget(self.use_btn)
        for key, slot in (
            ("dialog.new", self._new),
            ("dialog.edit", self._edit),
            ("dialog.delete", self._delete),
            ("dialog.import", self._import),
            ("dialog.export", self._export),
        ):
            button = QPushButton(t(key))
            button.clicked.connect(slot)
            bar.addWidget(button)
        bar.addStretch(1)
        close = QPushButton(t("dialog.close"))
        close.clicked.connect(self.accept)
        bar.addWidget(close)
        layout.addLayout(bar)
        self._refresh()

    def _refresh(self) -> None:
        keep, active = self._selected_id, self.active_id
        bold = self.list.font()
        bold.setBold(True)
        self.list.clear()
        row = 0
        for i, p in enumerate(self.store.all()):
            text = f"{p.name}  —  {p.username} @ {p.host}"
            item = QListWidgetItem(text)
            if p.id == active:  # icon and words, never colour alone
                item.setText(f"✔ {text}  ({t('dialog.profile_active')})")
                item.setFont(bold)
            item.setData(256, p.id)
            self.list.addItem(item)
            if p.id == keep:
                row = i
        if self.list.count():
            self.list.setCurrentRow(row)
        self._update_use()

    @property
    def active_id(self) -> str | None:
        return self._active()

    def _update_use(self) -> None:
        profile = self._selected()
        self._selected_id = profile.id if profile is not None else None
        self.use_btn.setEnabled(profile is not None and profile.id != self.active_id)

    def _use(self) -> None:
        """Make the selected profile the active one, then close."""
        profile = self._selected()
        if profile is None or self.on_use is None or profile.id == self.active_id:
            return
        self.accept()
        self.on_use(profile.id)

    def _selected(self) -> Profile | None:
        item = self.list.currentItem()
        if item is None:
            return None
        try:
            return self.store.get(item.data(256))
        except ConfigError:
            return None

    def _saved(self, profile: Profile | None) -> None:
        """``profile`` becomes the active one (a new profile); None keeps the active one."""
        if profile is not None:
            self._selected_id = profile.id
        self.on_change(profile)
        self._refresh()

    def _new(self) -> None:
        ProfileDialog(self, self.store, on_saved=self._saved).exec()

    def _edit(self) -> None:
        profile = self._selected()
        if profile is not None:
            # editing does not change the active profile ("Use this profile" does)
            ProfileDialog(
                self, self.store, profile=profile, on_saved=lambda _p: self._saved(None)
            ).exec()

    def _delete(self) -> None:
        profile = self._selected()
        if profile is None:
            return
        if not ask_yes_no(self, t("dialog.delete"), t("dialog.confirm_delete", name=profile.name)):
            return
        self.store.remove(profile.id)
        secrets.delete_password(profile.id)
        self._saved(None)

    def _import(self) -> None:
        src, _ = QFileDialog.getOpenFileName(self, filter="JSON (*.json)")
        if not src:
            return
        try:
            imported = self.store.import_from(Path(src))
        except ConfigError as exc:
            error(self, str(exc))
            return
        info(
            self,
            t("dialog.import"),
            t("cli.imported", count=len(imported)) + "\n" + t("cli.imported_hint"),
        )
        self._saved(None)

    def _export(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            self, dir="diamante-profiles-export.json", filter="JSON (*.json)"
        )
        if not dest:
            return
        try:
            count = self.store.export_to(Path(dest))
        except ConfigError as exc:
            error(self, str(exc))
            return
        info(self, t("dialog.export"), t("cli.exported", count=count, path=dest))
