"""Checks and address book tab of the domain card: try the external authentication
(CheckAuthConfig) and the external address book (CheckGalConfig) with the settings
saved on the domain, read the domain's certificate (GetDomainCert), and manage the
GAL synchronisation accounts (create, synchronise again, delete: plans with the usual
confirmation, dry run and audit), upload or remove the domain's own certificate.
Passwords typed here stay in memory for the one request; the bind password saved on
the domain is used but never shown."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.modules.accounts.api import validate_email
from diamante.modules.domains import api, directory, plans
from diamante.qt.dialogs import Dialog, ask_line
from diamante.qt.page import add_group, fit_columns, item_data, make_tree, mark, tree_item
from diamante.qt.widgets import StatusLabel, add_row, muted


def _buttons(dialog: QDialog, ok_key: str) -> Any:
    from diamante.modules.accounts.qt import _buttons as make

    return make(dialog, ok_key)


class _Form(Dialog):
    """A small form: ``values`` is None until accepted."""

    def __init__(self, parent: QWidget | None, title: str, ok_key: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.values: dict[str, str] | None = None
        self.form = QFormLayout(self)
        self.entries: dict[str, QLineEdit] = {}
        self.error = StatusLabel()
        self._ok_key = ok_key
        self.setMinimumWidth(460)

    def line(self, key: str, label: str, *, secret: bool = False, hint: str = "") -> QLineEdit:
        entry = QLineEdit()
        if secret:
            entry.setEchoMode(QLineEdit.EchoMode.Password)
        entry.setPlaceholderText(hint)
        add_row(self.form, label, entry)
        self.entries[key] = entry
        return entry

    def finish(self, note: str = "") -> None:
        if note:
            words = muted(note)
            words.setWordWrap(True)
            self.form.addRow(words)
        self.form.addRow(self.error)
        buttons = _buttons(self, self._ok_key)
        buttons.accepted.connect(self.collect)
        self.form.addRow(buttons)

    def required(self) -> tuple[str, ...]:
        return ()

    def collect(self) -> None:
        got = {k: e.text() for k, e in self.entries.items()}
        for key in self.required():
            if not got[key].strip():
                self.error.set("danger", t("dir.err.required"))
                self.entries[key].setFocus()
                return
        self.values = got
        self.accept()


class AuthTestDialog(_Form):
    def __init__(self, parent: QWidget | None, saved_password: bool) -> None:
        super().__init__(parent, t("dir.auth.title"), "dir.try")
        self.line("name", t("dir.auth.user"))
        self.line("password", t("dir.auth.password"), secret=True)
        hint = t("dir.bind.saved") if saved_password else t("dir.bind.none")
        self.line("bind", t("dir.bind.password"), secret=True, hint=hint)
        self.finish(t("dir.auth.note"))

    def required(self) -> tuple[str, ...]:
        return ("name", "password")


class GalTestDialog(_Form):
    def __init__(self, parent: QWidget | None, saved_password: bool) -> None:
        super().__init__(parent, t("dir.gal.title"), "dir.try")
        self.line("query", t("dir.gal.query"))
        hint = t("dir.bind.saved") if saved_password else t("dir.bind.none")
        self.line("bind", t("dir.bind.password"), secret=True, hint=hint)
        self.finish(t("dir.gal.note"))

    def required(self) -> tuple[str, ...]:
        return ("query",)


class NewGalAccountDialog(_Form):
    def __init__(self, parent: QWidget | None, domain: str, servers: list[str]) -> None:
        super().__init__(parent, t("dir.sync.new_title"), "account.f.build")
        self.line("account", t("dir.sync.account")).setText(f"galsync@{domain}")
        self.line("source", t("dir.sync.source"), hint="zimbra")
        self.kind = QComboBox()
        for kind in directory.GAL_TYPES:
            self.kind.addItem(t(f"dir.sync.type.{kind}"), kind)
        add_row(self.form, t("dir.sync.type"), self.kind)
        self.server = QComboBox()
        self.server.setEditable(not servers)
        self.server.addItems(servers)
        add_row(self.form, t("dir.sync.server"), self.server)
        self.line("folder", t("dir.sync.folder"), hint=t("dir.sync.folder_hint"))
        self.finish(t("dir.sync.new_note"))

    def required(self) -> tuple[str, ...]:
        return ("account", "source")

    def collect(self) -> None:
        try:
            validate_email(self.entries["account"].text(), "account")
        except ValueError as exc:
            self.error.set("danger", str(exc))
            return
        if not self.server.currentText().strip():
            self.error.set("danger", t("dir.err.required"))
            return
        super().collect()
        if self.values is not None:
            self.values["type"] = str(self.kind.currentData())
            self.values["server"] = self.server.currentText().strip()


class CertDialog(Dialog):
    """Choose the three PEM files. ``files`` is None until they are read without
    errors; the key is never shown, only its file name."""

    KINDS = ("cert", "chain", "key")

    def __init__(self, parent: QWidget | None, domain: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("cert.dialog", name=domain))
        self.setMinimumWidth(560)
        self.files: directory.CertFiles | None = None
        form = QFormLayout(self)
        self.paths: dict[str, QLineEdit] = {}
        for kind in self.KINDS:
            entry = QLineEdit()
            entry.setPlaceholderText(t(f"cert.hint.{kind}"))
            browse = QPushButton(t("cert.browse"))
            browse.setAccessibleName(t("cert.browse_for", kind=t(f"cert.kind.{kind}")))
            browse.clicked.connect(lambda _=False, e=entry: self.browse(e))
            row = QHBoxLayout()
            row.addWidget(entry, 1)
            row.addWidget(browse)
            holder = QWidget()
            holder.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            entry.setAccessibleName(t(f"cert.kind.{kind}"))
            form.addRow(t(f"cert.kind.{kind}"), holder)
            self.paths[kind] = entry
        note = muted(t("cert.dialog.note"))
        note.setWordWrap(True)
        form.addRow(note)
        self.error = StatusLabel()
        form.addRow(self.error)
        buttons = _buttons(self, "account.f.build")
        buttons.accepted.connect(self.collect)
        form.addRow(buttons)

    def browse(self, entry: QLineEdit) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, t("cert.browse"), "", "PEM (*.pem *.crt *.cer *.key);;* (*)"
        )
        if chosen:
            entry.setText(chosen)

    def collect(self) -> None:
        get = {k: e.text() for k, e in self.paths.items()}
        try:
            self.files = directory.read_cert_files(get["cert"], get["key"], get["chain"])
        except ValueError as exc:
            self.files = None
            self.error.set("danger", str(exc))
            return
        self.accept()


class DirectoryTab(QWidget):
    """``page``: the Domains page (``start``, ``client``, ``runner``, ``status``)."""

    def __init__(self, page: Any) -> None:
        super().__init__()
        self.page = page
        self.domain: api.Domain | None = None
        self.accounts: list[directory.GalAccount] = []
        box = QVBoxLayout(self)
        # Two short rows each: one long row would squeeze the list beside the card.
        box.addLayout(
            page.row(
                page.button("dir.auth.try", self.try_auth),
                page.button("dir.gal.try", self.try_gal),
            )
        )
        box.addLayout(
            page.row(
                page.button("dir.cert.read", self.read_cert),
                page.button("cert.upload", self.upload_cert),
                page.danger(page.button("cert.remove", self.remove_cert)),
            )
        )
        self.result = make_tree([t("dir.col.item"), t("dir.col.value")], empty=t("dir.empty"))
        self.result.setAccessibleName(t("dir.result"))
        self.result.setRootIsDecorated(True)
        box.addWidget(self.result, 2)
        group = QGroupBox(t("dir.sync.group"))
        inner = QVBoxLayout(group)
        inner.addLayout(
            page.row(
                page.button("dir.sync.read", self.read_accounts),
                page.button("dir.sync.new", self.new_account),
            )
        )
        inner.addLayout(
            page.row(
                page.button("dir.sync.run", self.sync_account),
                page.button("dir.sync.reset", lambda: self.sync_account(reset=True)),
                page.danger(page.button("dir.sync.delete", self.delete_account)),
            )
        )
        self.sync_tree = make_tree(
            [t("dir.sync.col.account"), t("dir.sync.col.server"), t("dir.sync.col.sources")],
            empty=t("dir.sync.empty"),
        )
        self.sync_tree.setAccessibleName(t("dir.sync.group"))
        inner.addWidget(self.sync_tree, 1)
        box.addWidget(group, 1)
        note = muted(t("dir.note"))
        note.setWordWrap(True)
        box.addWidget(note)

    def show_domain(self, domain: api.Domain | None) -> None:
        self.domain = domain
        self.accounts = []
        self.result.clear()
        self.sync_tree.clear()

    # -- checks ------------------------------------------------------------------
    def _show(self, title: str, rows: list[tuple[str, str, str | None]]) -> None:
        self.result.clear()
        add_group(self.result, title, [((k, v), None, kind) for k, v, kind in rows])
        fit_columns(self.result)

    def _ready(self, problem: str | None) -> api.Domain | None:
        if self.domain is None or self.page.busy:
            return None
        if problem:
            self.page.status.set("warning", t(problem))
            return None
        return self.domain

    def _run(self, work: Any, done: Any) -> None:
        def safe() -> Any:
            try:
                return work(self.page.client())
            except ValueError:
                raise
            except Exception:
                self.page.drop_client()
                raise

        self.page.start(safe, done, text=t("dir.working"), failed_key="queue.error")

    def try_auth(self) -> None:
        domain = self.domain
        if self._ready(directory.auth_problem(domain) if domain else None) is None:
            return
        assert domain is not None
        dialog = AuthTestDialog(self, bool(domain.get(directory.AUTH_PASSWORD)))
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        got = dialog.values

        def done(check: directory.AuthCheck) -> None:
            self.show_auth(check)

        self._run(
            lambda c: directory.check_auth(c, domain, got["name"], got["password"], got["bind"]),
            done,
        )

    def show_auth(self, check: directory.AuthCheck) -> None:
        kind = None if check.ok else "danger"
        rows = [(t("dir.outcome"), t("dir.ok") if check.ok else t("dir.failed"), kind)]
        if not check.ok:
            rows.append((t("dir.code"), check.code, kind))
        if check.message:
            rows.append((t("dir.message"), check.message, kind))
        if check.bind_dn:
            rows.append((t("dir.auth.bind_dn"), check.bind_dn, None))
        self._show(t("dir.auth.title"), rows)
        self.page.status.set("ok" if check.ok else "danger", rows[0][1])

    def try_gal(self) -> None:
        domain = self.domain
        if self._ready(directory.gal_problem(domain) if domain else None) is None:
            return
        assert domain is not None
        dialog = GalTestDialog(self, bool(domain.get(directory.GAL_PASSWORD)))
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        got = dialog.values
        self._run(
            lambda c: directory.check_gal(c, domain, got["query"], got["bind"]), self.show_gal
        )

    def show_gal(self, check: directory.GalCheck) -> None:
        kind = None if check.ok else "danger"
        rows = [(t("dir.outcome"), t("dir.ok") if check.ok else t("dir.failed"), kind)]
        if not check.ok:
            rows.append((t("dir.code"), check.code, kind))
        if check.message:
            rows.append((t("dir.message"), check.message, kind))
        rows.append((t("dir.gal.found"), str(len(check.contacts)), None))
        for contact in check.contacts:
            shown = [v for f in directory.CONTACT_FIELDS for v in contact.get(f, [])[:1] if v] or [
                ", ".join(f"{k}={v[0]}" for k, v in sorted(contact.items()) if v)
            ]
            rows.append((t("dir.gal.contact"), " · ".join(shown), None))
        self._show(t("dir.gal.title"), rows)
        self.page.status.set("ok" if check.ok else "danger", rows[0][1])

    def read_cert(self) -> None:
        domain = self._ready(None)
        if domain is None:
            return
        self._run(lambda c: directory.domain_cert(c, domain.id), self.show_cert)

    def show_cert(self, certs: list[directory.Cert]) -> None:
        rows: list[tuple[str, str, str | None]] = []
        for cert in certs:
            for key, value in (
                ("dir.cert.server", cert.server),
                ("dir.cert.type", cert.type),
                ("dir.cert.subject", cert.subject),
                ("dir.cert.issuer", cert.issuer),
                ("dir.cert.from", cert.not_before),
                ("dir.cert.until", cert.not_after),
                ("dir.cert.names", cert.alt_names),
            ):
                if value:
                    rows.append((t(key), value, None))
        if not rows:
            rows.append((t("dir.outcome"), t("dir.cert.none"), "warning"))
        self._show(t("dir.cert.title"), rows)
        self.page.status.set("ok" if certs else "warning", t("dir.cert.read_n", count=len(certs)))

    def upload_cert(self) -> None:
        domain = self._ready(None)
        if domain is None:
            return
        dialog = CertDialog(self, domain.name)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.files is None:
            return
        files = dialog.files
        self.page.runner.build(
            lambda _c: plans.plan_cert_upload(domain, files), reload=None, after=self.read_cert
        )

    def remove_cert(self) -> None:
        domain = self._ready(None)
        if domain is None:
            return
        self.page.runner.build(lambda _c: plans.plan_cert_remove(domain), reload=None)

    # -- GAL synchronisation accounts ----------------------------------------------
    def read_accounts(self) -> None:
        domain = self._ready(None)
        if domain is None:
            return

        def work(client: Any) -> list[directory.GalAccount]:
            fresh = api.get_domain(client, domain.name)  # the ids as they are now
            return directory.gal_accounts(client, fresh)

        self._run(work, self.show_accounts)

    def show_accounts(self, accounts: list[directory.GalAccount]) -> None:
        self.accounts = accounts
        self.sync_tree.clear()
        for account in accounts:
            sources = ", ".join(
                f"{s.name} ({t(f'dir.sync.type.{s.gal_type}') if s.gal_type else '?'})"
                for s in account.sources
            )
            row = (account.name, account.host, account.error or sources or t("dir.sync.none"))
            self.sync_tree.addTopLevelItem(
                mark(tree_item(row, account.id), "warning" if account.error else None)
            )
        fit_columns(self.sync_tree)
        self.page.status.set("ok", t("dir.sync.read_n", count=len(accounts)))

    def _chosen(self) -> directory.GalAccount | None:
        items = self.sync_tree.selectedItems()
        if not items and self.sync_tree.topLevelItemCount() == 1:
            items = [self.sync_tree.topLevelItem(0)]
        chosen = next((a for a in self.accounts if items and a.id == item_data(items[0])), None)
        if chosen is None:
            self.page.status.set("warning", t("dir.sync.choose"))
        return chosen

    def new_account(self) -> None:
        domain = self._ready(None)
        if domain is None:
            return
        servers = sorted(self.page.server_names())
        dialog = NewGalAccountDialog(self, domain.name, servers)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        got = dialog.values
        self.page.runner.build(
            lambda _c: plans.plan_gal_create(
                domain.name,
                got["source"],
                got["account"],
                got["type"],
                got["server"],
                got["folder"],
            ),
            reload=None,
            after=self.read_accounts,
        )

    def sync_account(self, reset: bool = False) -> None:
        account = self._chosen()
        if account is None or self.page.busy:
            return
        self.page.runner.build(lambda _c: plans.plan_gal_sync(account, reset=reset), reload=None)

    def delete_account(self) -> None:
        account = self._chosen()
        if account is None or self.page.busy:
            return
        typed = ask_line(self, t("dom.delete_title"), t("dom.delete_label", name=account.name))
        if typed is None:
            return
        if typed.strip().lower() != account.name.lower():
            self.page.status.set("warning", t("dom.delete_mismatch"))
            return
        self.page.runner.build(
            lambda _c: plans.plan_gal_delete(account), reload=None, after=self.read_accounts
        )
