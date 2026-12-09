"""Accounts page (Qt).

Looking an account up is read-only. Every change is built as a plan in the background
(read-only calls), confirmed in a dialog that lists every step, then run (or dry-run) in
the background; per-step results are shown and the account is reloaded.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.modules.accounts import MODULE_ID, api, plans
from diamante.qt.page import ModulePage
from diamante.qt.plans import PlanRunner
from diamante.qt.widgets import ReadOnlyText, StatusLabel, add_row, muted

KIND = "account"


def account_lines(
    account: api.Account, lists: list[api.Membership], cos: list[api.Cos]
) -> list[str]:
    cos_names = {c.id: c.name for c in cos}
    lines = [account.name, f"ID: {account.id}", ""]
    for key in api.ACCOUNT_ATTRS:
        values = account.values(key)
        if not values or key == "zimbraMailAlias":
            continue
        shown = [cos_names.get(v, v) for v in values] if key == "zimbraCOSId" else values
        lines.append(f"{key}: {', '.join(shown)}")
    lines += ["", f"{t('account.aliases')}: {', '.join(account.aliases) or '-'}", ""]
    lines.append(t("account.lists_header", count=len(lists)))
    lines += [f"  {m.name}" + (f"  (via {m.via})" if m.via else "") for m in lists]
    return lines


class AccountsPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "account.title")
        self.account: api.Account | None = None
        self.lists: list[api.Membership] = []

        self.name = QLineEdit()
        self.name.setPlaceholderText("user@example.org")
        self.name.setMinimumWidth(320)
        self.name.returnPressed.connect(lambda: self.load())
        label = QLabel(t("account.account"))
        label.setBuddy(self.name)
        self.name.setAccessibleName(t("account.account"))
        self.root.addLayout(
            self.row(
                label,
                self.name,
                self.button("account.load", lambda: self.load()),
                self.button("account.new", self.new_account),
            )
        )

        split = QSplitter()
        self.info = ReadOnlyText(wrap=True)
        self.info.setAccessibleName(t("account.title"))
        self.info.set_lines([t("account.press_load")])
        split.addWidget(self.info)
        split.addWidget(self._side())
        split.setStretchFactor(0, 1)
        self.root.addWidget(split, 1)

        self.results = ReadOnlyText(wrap=True)
        self.results.setAccessibleName(t("qt.results"))
        self.results.setMaximumHeight(160)
        self.root.addWidget(self.results)
        self.root.addWidget(self.status)
        self.runner = PlanRunner(self, self.results)
        if hasattr(app, "register_opener"):
            app.register_opener(KIND, MODULE_ID, self.load)

    def _side(self) -> QWidget:
        side = QWidget()
        box = QVBoxLayout(side)
        box.addWidget(self.make_dry_run())
        hint = self.read_only_hint("queue.read_only_hint")
        if hint is not None:
            box.addWidget(hint)

        status_group = QGroupBox(t("account.off.status"))
        sg = QVBoxLayout(status_group)
        self.lock_status = QComboBox()
        self.lock_status.addItems(list(plans.LOCK_STATUSES))
        self.lock_status.setAccessibleName(t("account.off.status"))
        sg.addWidget(self.lock_status)
        sg.addWidget(self.button("account.lock", self.lock))
        sg.addWidget(self.button("account.unlock", self.unlock))
        sg.addWidget(self.button("account.reset_password", self.reset_password))
        box.addWidget(status_group)

        alias_group = QGroupBox(t("account.aliases"))
        ag = QVBoxLayout(alias_group)
        self.alias = QLineEdit()
        self.alias.setPlaceholderText(t("account.alias_hint"))
        self.alias.setAccessibleName(t("account.aliases"))
        ag.addWidget(self.alias)
        ag.addLayout(
            _pair(
                self.button("account.alias_add", lambda: self.aliases(add=True)),
                self.button("account.alias_remove", lambda: self.aliases(add=False)),
            )
        )
        box.addWidget(alias_group)

        list_group = QGroupBox(t("account.list"))
        lg = QVBoxLayout(list_group)
        self.dl = QLineEdit()
        self.dl.setPlaceholderText(t("account.list_hint"))
        self.dl.setAccessibleName(t("account.list"))
        lg.addWidget(self.dl)
        lg.addLayout(
            _pair(
                self.button("account.list_add", lambda: self.list_member(add=True)),
                self.button("account.list_remove", lambda: self.list_member(add=False)),
            )
        )
        box.addWidget(list_group)

        box.addWidget(self.danger(self.button("account.offboard", self.offboard)))
        box.addStretch(1)
        return side

    # -- load --------------------------------------------------------------------
    def load(self, name: str | None = None) -> None:
        name = (name or self.name.text()).strip()
        if self.busy or self.profile is None or not name:
            return
        self.name.setText(name)

        def work() -> tuple[api.Account, list[api.Membership], list[api.Cos]]:
            try:
                client = self.client()
                account = api.get_account(client, name)
                return account, api.account_membership(client, account.name), api.all_cos(client)
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.loaded, text=t("queue.loading"), failed_key="queue.error")

    def loaded(self, result: tuple[api.Account, list[api.Membership], list[api.Cos]]) -> None:
        self.account, self.lists, cos = result
        self.info.set_lines(account_lines(self.account, self.lists, cos))
        self.status.set("ok", t("account.loaded", name=self.account.name))
        if hasattr(self.app, "remember"):
            self.app.remember(KIND, self.account.name)

    # -- actions -----------------------------------------------------------------
    def _need_account(self) -> api.Account | None:
        if self.account is None:
            self.status.set("warning", t("account.press_load"))
        return self.account

    def plan(self, build: Any, *, after: Any = None) -> None:
        account = self._need_account()
        if account is None:
            return
        self.runner.build(lambda c: build(c, account), after=after, reload=self.load)

    def lock(self) -> None:
        status = self.lock_status.currentText()
        self.plan(lambda _c, a: plans.plan_status(a, status))

    def unlock(self) -> None:
        self.plan(lambda _c, a: plans.plan_status(a, "active"))

    def reset_password(self) -> None:
        new = plans.generate_password()
        self.plan(
            lambda _c, a: plans.plan_password(a, new, must_change=True),
            after=lambda: show_password(self, new),
        )

    def aliases(self, *, add: bool) -> None:
        alias = self.alias.text()
        self.plan(
            lambda _c, a: (
                plans.plan_aliases(a, [alias], []) if add else plans.plan_aliases(a, [], [alias])
            )
        )

    def list_member(self, *, add: bool) -> None:
        dl = self.dl.text()
        self.plan(
            lambda c, a: (
                plans.plan_lists(c, a, [dl], []) if add else plans.plan_lists(c, a, [], [dl])
            )
        )

    def offboard(self) -> None:
        account = self._need_account()
        if account is None:
            return
        dialog = OffboardingDialog(self, account.name)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.options is not None:
            options = dialog.options
            self.plan(lambda c, a: plans.plan_offboarding(c, a, options))

    def new_account(self) -> None:
        if self.busy or self.profile is None:
            return
        dialog = NewAccountDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        self.create(*dialog.values)

    def create(self, name: str, attrs: dict[str, api.AttrValue], cos: str | None) -> None:
        password = plans.generate_password()
        attrs = {**attrs, "zimbraPasswordMustChange": "TRUE"}

        def build(client: Any) -> plans.Plan:
            if cos:
                match = [c for c in api.all_cos(client) if c.name == cos]
                if not match:
                    raise ValueError(t("account.unknown_cos", name=cos))
                attrs["zimbraCOSId"] = match[0].id
            return plans.plan_create(name, password=password, attrs=attrs, cos_name=cos)

        self.runner.build(build, after=lambda: show_password(self, password), reload=self.load)


def _pair(a: QWidget, b: QWidget) -> QHBoxLayout:
    box = QHBoxLayout()
    box.addWidget(a)
    box.addWidget(b)
    return box


def _buttons(dialog: QDialog, ok_key: str) -> QDialogButtonBox:
    buttons = QDialogButtonBox()
    ok = buttons.addButton(t(ok_key), QDialogButtonBox.ButtonRole.AcceptRole)
    buttons.addButton(t("dialog.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
    ok.setDefault(True)
    buttons.rejected.connect(dialog.reject)
    return buttons


class OffboardingDialog(QDialog):
    """Collects the offboarding options; ``options`` is None if cancelled."""

    def __init__(self, parent: QWidget | None, account: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("account.offboard_title", name=account))
        self.options: plans.OffboardingOptions | None = None
        form = QFormLayout(self)
        self.status = QComboBox()
        self.status.addItems([*plans.LOCK_STATUSES, "keep"])
        add_row(form, t("account.off.status"), self.status)
        self.hide = QCheckBox(t("account.off.hide"))
        self.hide.setChecked(True)
        self.lists = QCheckBox(t("account.off.lists"))
        self.lists.setChecked(True)
        self.aliases = QCheckBox(t("account.off.aliases"))
        for box in (self.hide, self.lists, self.aliases):
            form.addRow(box)
        self.forward = QLineEdit()
        self.forward.setPlaceholderText("colleague@example.org")
        add_row(form, t("account.off.forward"), self.forward)
        self.local_copy = QCheckBox(t("account.off.local_copy"))
        self.local_copy.setChecked(True)
        form.addRow("", self.local_copy)
        self.reply = QPlainTextEdit()
        self.reply.setTabChangesFocus(True)
        self.reply.setMaximumHeight(110)
        add_row(form, t("account.off.auto_reply"), self.reply)
        self.note = QLineEdit()
        add_row(form, t("account.off.note"), self.note)
        buttons = _buttons(self, "account.off.build")
        buttons.accepted.connect(self.collect)
        form.addRow(buttons)

    def collect(self) -> None:
        status = self.status.currentText()
        self.options = plans.OffboardingOptions(
            status=None if status == "keep" else status,
            hide_in_gal=self.hide.isChecked(),
            remove_from_lists=self.lists.isChecked(),
            forward_to=self.forward.text().strip() or None,
            keep_local_copy=self.local_copy.isChecked(),
            auto_reply=self.reply.toPlainText().strip() or None,
            remove_aliases=self.aliases.isChecked(),
            note=self.note.text().strip() or None,
        )
        self.accept()


class NewAccountDialog(QDialog):
    """``values`` = (name, attrs, cos name or None), or None if cancelled."""

    FIELDS = (
        ("name", "account.f.name"),
        ("displayName", "account.f.display_name"),
        ("givenName", "account.f.given_name"),
        ("sn", "account.f.surname"),
        ("cos", "account.f.cos"),
    )

    def __init__(self, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("account.new"))
        self.values: tuple[str, dict[str, api.AttrValue], str | None] | None = None
        form = QFormLayout(self)
        self.entries: dict[str, QLineEdit] = {}
        for key, label in self.FIELDS:
            entry = QLineEdit()
            add_row(form, t(label), entry)
            self.entries[key] = entry
        self.entries["name"].setPlaceholderText("user@example.org")
        form.addRow(muted(t("account.f.password_note")))
        self.error = StatusLabel()
        form.addRow(self.error)
        buttons = _buttons(self, "account.f.build")
        buttons.accepted.connect(self.collect)
        form.addRow(buttons)

    def collect(self) -> None:
        get = {k: e.text().strip() for k, e in self.entries.items()}
        try:
            name = api.validate_email(get["name"], "account")
        except ValueError as exc:
            self.error.set("danger", str(exc))
            self.entries["name"].setFocus()
            return
        attrs: dict[str, api.AttrValue] = {
            k: get[k] for k in ("displayName", "givenName", "sn") if get[k]
        }
        self.values = (name, attrs, get["cos"] or None)
        self.accept()


class PasswordDialog(QDialog):
    """Shows a generated password once, selectable for copying; never logged."""

    def __init__(self, parent: QWidget | None, password: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("account.password_title"))
        box = QVBoxLayout(self)
        text = QLabel(t("account.password_once"))
        text.setWordWrap(True)
        box.addWidget(text)
        self.field = QLineEdit(password)
        self.field.setReadOnly(True)
        self.field.setAccessibleName(t("account.password_title"))
        font = self.field.font()
        font.setFamily("Consolas")
        font.setPointSize(font.pointSize() + 2)
        self.field.setFont(font)
        text.setBuddy(self.field)
        box.addWidget(self.field)
        copy = QPushButton(t("account.copy"))
        copy.clicked.connect(lambda: QApplication.clipboard().setText(password))
        close = QPushButton(t("dialog.close"))
        close.setDefault(True)
        close.clicked.connect(self.accept)
        box.addLayout(_pair(copy, close))


def show_password(parent: QWidget, password: str) -> None:
    PasswordDialog(parent, password).exec()
