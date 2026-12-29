"""Accounts page (Qt).

Looking an account up is read-only. Every change is built as a plan in the background
(read-only calls), confirmed in a dialog that lists every step, then run (or dry-run) in
the background; per-step results are shown and the account is reloaded.

The card is also the person card (M19): the "Seen from the other side" tab shows what the
person can open, for whom they can send, who forwards mail to them and where they appear
(the folders shared with them only on request: every mailbox of the domain is asked),
"Open mailbox" goes to the Mailbox page, and the open sessions are read on request.
"""

from __future__ import annotations

import queue
from datetime import UTC, datetime, timedelta
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.modules.accounts import (
    MODULE_ID,
    api,
    features,
    maintenance,
    plans,
    quota,
    shares,
    text,
)
from diamante.modules.accounts.qt_features import FeaturesTab
from diamante.modules.accounts.qt_mail import (
    AccessTab,
    ForwardingTab,
    GeneralTab,
    OutOfOfficeTab,
    SendRightsTab,
)
from diamante.modules.accounts.qt_quota import UnifiedQuotaTab
from diamante.modules.audit_reports.api import Share, shares_of
from diamante.modules.audit_reports.model import RunControl
from diamante.modules.logins.api import LoginInfo, Sessions, all_sessions, login_info
from diamante.modules.reverse.api import SEARCHES, Person, Result, add_shares, reverse_person
from diamante.modules.reverse.qt import ReverseView
from diamante.qt.browser import ObjectBrowser
from diamante.qt.card import AttributeTable, CardStart, ObjectCard
from diamante.qt.dialogs import Dialog, ask_line
from diamante.qt.objects import DuplicateDialog, ask_duplicate
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    fit_columns,
    item_data,
    make_tree,
    set_tree_menu,
    tree_item,
)
from diamante.qt.plans import PlanRunner
from diamante.qt.widgets import StatusLabel, add_row, muted

KIND = "account"
POLL_MS = 150


STATUS_BADGE = {
    "active": "ok",
    "locked": "danger",
    "closed": "danger",
    "lockout": "warning",
    "maintenance": "warning",
    "pending": "warning",
}
STATE_ATTRS = (
    "zimbraAccountStatus",
    "zimbraLastLogonTimestamp",
    "zimbraCreateTimestamp",
    "zimbraPasswordMustChange",
    "zimbraHideInGal",
    "zimbraPrefMailForwardingAddress",
    "zimbraMailForwardingAddress",
    "zimbraPrefMailLocalDeliveryDisabled",
    "zimbraPrefOutOfOfficeReplyEnabled",
)


def _when(value: datetime | None) -> str:
    return f"{value.astimezone():%Y-%m-%d %H:%M}" if value else "—"


def session_rows(found: Sessions, name: str) -> list[tuple[str, str]]:
    """Open sessions of ``name`` as rows of the "Status and access" tab."""
    rows = [
        (
            t(f"logins.session.{s.kind}"),
            t("account.sessions.row", created=_when(s.created), used=_when(s.accessed)),
        )
        for s in sorted(
            found.of(name), key=lambda s: (s.kind, s.created.timestamp() if s.created else 0)
        )
    ] or [(t("account.sessions.title"), t("account.sessions.none"))]
    if found.errors:
        rows.append(
            (
                t("account.sessions.title"),
                t("logins.sessions_partial", types=", ".join(sorted(found.errors))),
            )
        )
    return rows


def login_rows(info: LoginInfo | None, now: datetime | None = None) -> list[tuple[str, str]]:
    """Logins and lockout in words, first rows of the "Status and access" tab."""
    if info is None:
        return [(t("account.login.title"), t("account.login.unavailable"))]
    now = now or datetime.now(UTC)
    rows = [
        (
            t("account.login.last"),
            _when(info.last_logon) if info.last_logon else t("account.login.never"),
        ),
        (t("account.login.password_changed"), _when(info.password_changed)),
    ]
    expires = info.password_expires
    if expires is None:
        rows.append((t("account.login.password_expires"), t("account.login.no_expiry")))
    else:
        word = t("account.login.expired") if expires <= now else ""
        rows.append((t("account.login.password_expires"), f"{_when(expires)} {word}".strip()))
    if info.lockout_enabled:
        policy = t(
            "account.login.policy",
            max=info.max_failures or "?",
            duration=_duration(info.lockout_duration),
        )
    else:
        policy = t("account.login.policy_off")
    rows.append((t("account.login.lockout_policy"), policy))
    rows.append((t("account.login.failures"), str(len(info.failures))))
    if info.status == "lockout":
        if info.locked_out(now):
            until = (
                _when(info.locked_until) if info.locked_until else t("account.login.until_admin")
            )
            state = t("account.login.locked", until=until)
        else:
            state = t("account.login.lockout_over")
        rows.append((t("account.login.lockout"), f"{state} ({_when(info.locked_at)})"))
    return rows


def _duration(value: timedelta | None) -> str:
    if value is None:
        return "?"
    seconds = int(value.total_seconds())
    if seconds == 0:
        return t("account.login.until_admin")
    if seconds % 3600 == 0:
        return f"{seconds // 3600} h"
    if seconds % 60 == 0:
        return f"{seconds // 60} min"
    return f"{seconds} s"


def account_lines(
    account: api.Account, lists: list[api.Membership], cos: list[api.Cos]
) -> list[str]:
    """Plain-text summary (kept for copy / logs)."""
    lines = [account.name, f"ID: {account.id}", ""]
    lines += [f"{k}: {v}" for k, v in attribute_rows(account, cos)]
    lines += ["", f"{t('account.aliases')}: {', '.join(account.aliases) or '-'}", ""]
    lines.append(t("account.lists_header", count=len(lists)))
    lines += [f"  {m.name}" + (f"  (via {m.via})" if m.via else "") for m in lists]
    return lines


def attribute_rows(account: api.Account, cos: list[api.Cos]) -> list[tuple[str, str]]:
    """The General tab: labels and values in words (classes of service by name)."""
    return text.rows(account, {c.id: c.name for c in cos})


def status_rows(account: api.Account, login: LoginInfo | None) -> list[tuple[str, str]]:
    """The "Status and access" tab: logins in words, then the state attributes in words
    (the last login only once, from the login rows when they could be read)."""
    attrs = [a for a in STATE_ATTRS if login is None or a != "zimbraLastLogonTimestamp"]
    return [*login_rows(login), *text.rows(account, attrs=attrs, missing="—")]


def status_badges(account: api.Account) -> list[tuple[str, str]]:
    status = account.status or "active"
    badges = [(STATUS_BADGE.get(status, "warning"), t(f"account.state.{status}"))]
    if account.get("zimbraHideInGal") == "TRUE":
        badges.append(("warning", t("account.badge.hidden")))
    if account.get("zimbraPasswordMustChange") == "TRUE":
        badges.append(("warning", t("account.badge.must_change")))
    if account.get("zimbraPrefMailForwardingAddress") or account.get("zimbraMailForwardingAddress"):
        badges.append(("warning", t("account.badge.forwarding")))
    if account.get("zimbraPrefOutOfOfficeReplyEnabled") == "TRUE":
        badges.append(("info", t("account.badge.ooo")))
    return badges


class AccountsPage(ModulePage):
    """An account card: header with status badges, an action bar and sub-tabs (General,
    Aliases, Lists, Status and access). Every change is a plan confirmed in a dialog."""

    def __init__(self, app: Any) -> None:
        super().__init__(app, "account.title")
        self.account: api.Account | None = None
        self.lists: list[api.Membership] = []
        self.cos: list[api.Cos] = []
        self.state_rows: list[tuple[str, str]] = []
        self.control: RunControl | None = None  # the walk for received shares
        self.events: queue.Queue[tuple[int, int, str]] = queue.Queue()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)

        # the address of the open account; it is typed in the list's box (or in the
        # search box of the window), so this one is never shown
        self.name = QLineEdit(self)
        self.name.setAccessibleName(t("account.account"))
        self.name.hide()
        self.reload_btn = self.button("account.reload", lambda: self.reload())
        self.header.addWidget(self.primary(self.button("account.new", self.new_account)))

        self.start_panel = CardStart(
            t("account.press_load"), lambda name: self.load(name), app=app, kind=KIND
        )
        self.card = ObjectCard(
            t("account.press_load"), on_close=self.close_card, start=self.start_panel
        )
        if hasattr(app, "register_duplicator"):
            app.register_duplicator(KIND, MODULE_ID, self.duplicate)
        self.card.add_object_actions(
            app, KIND, lambda: self.account.name if self.account is not None else ""
        )
        self.card.add_menu_action(
            t("account.status_menu"),
            [(t("account.unlock"), self.unlock)]
            + [
                (t(f"account.state.{s}"), lambda s=s: self.set_status(s))
                for s in plans.LOCK_STATUSES
            ],
        )
        self.card.add_menu_action(
            t("maint.menu"),
            [
                (t("account.open_mailbox"), self.open_mailbox),
                (t("maint.size_action"), self.mailbox_size),
                (t("maint.recalc"), lambda: self.maintain(maintenance.plan_recalculate)),
                (t("maint.reindex"), lambda: self.maintain(maintenance.plan_reindex)),
                (t("maint.index_status"), self.index_status),
                (t("maint.cancel"), lambda: self.maintain(maintenance.plan_cancel_reindex)),
            ],
        )
        self.card.add_action(self.button("account.reset_password", self.reset_password))
        more = self.card.add_menu_action(
            t("account.more_menu"),
            [
                (t("account.rename"), self.rename),
                (t("account.offboard"), self.offboard),
                (t("account.delete"), self.delete),
            ],
        )
        more.setToolTip(t("account.more_tip"))
        self.card.end_actions()
        self.card.add_header_button(self.reload_btn)

        self.card.add_tab_group(t("account.group.account"))
        self.general_tab = GeneralTab(
            self.row(self.primary(self.button("account.general.save", self.save_general)))
        )
        self.general = self.general_tab.info  # the read-only rows
        self.card.add_tab(self.general_tab, t("account.tab.general"))
        self.features = FeaturesTab(
            self.row(self.primary(self.button("account.features.save", self.save_features)))
        )
        self.features_index = self.card.add_tab(self.features, t("account.tab.features"))
        self.features_of = ""  # whose features are shown (read when the tab is opened)
        self.card.tabs.currentChanged.connect(self._tab_changed)
        self.card.add_tab_group(t("account.group.names"))
        self.aliases_index = self.card.add_tab(self._aliases_tab(), t("account.aliases"))
        self.lists_index = self.card.add_tab(self._lists_tab(), t("account.tab.lists"))
        self.card.add_tab_group(t("account.group.mail"))
        self.ooo = OutOfOfficeTab(
            self.row(self.primary(self.button("account.ooo.save", self.save_out_of_office)))
        )
        self.card.add_tab(self.ooo, t("account.tab.ooo"))
        self.forwarding = ForwardingTab(
            self.row(self.primary(self.button("account.fwd.save", self.save_forwarding)))
        )
        self.card.add_tab(self.forwarding, t("account.tab.forwarding"))
        self.card.add_tab_group(t("account.group.access"))
        self.rights = SendRightsTab(
            self.button("account.rights.grant", self.grant_rights),
            self.button("account.rights.remove_selected", self.revoke_selected),
            self.revoke_selected,
        )
        self.rights_index = self.card.tabs.count()
        self.card.add_tab(self.rights, t("account.tab.rights"))
        self.access = AccessTab(
            self.button("account.access.grant", self.grant_access),
            self.button("account.access.remove_selected", self.revoke_access),
            self.revoke_access,
        )
        self.access_index = self.card.tabs.count()
        self.card.add_tab(self.access, t("account.tab.access"))
        self.card.add_tab_group(t("account.group.more"))
        self.state = AttributeTable()
        self.sessions_btn = self.button("account.sessions.load", self.load_sessions)
        self.sessions_btn.setToolTip(t("account.sessions.hint"))
        self.state.layout().addLayout(
            self.row(self.sessions_btn, muted(t("account.sessions.hint")))
        )
        self.card.add_tab(self.state, t("account.tab.state"))
        self.reverse_index = self.card.tabs.count()
        self.card.add_tab(self._reverse_tab(), t("account.tab.reverse"))
        self.all_attrs = AttributeTable()
        self.card.add_tab(self.all_attrs, t("account.tab.all"))
        self.uquota = UnifiedQuotaTab(self, self.card.tabs, quota.account_rows)
        self.card.add_tab(self.uquota, t("uquota.tab"))

        self.browser = ObjectBrowser(self, "account", lambda name: self.load(name))
        side = QSplitter(Qt.Orientation.Horizontal)
        side.addWidget(self.browser)
        side.addWidget(self.card)
        side.setSizes([310, 900])
        side.setChildrenCollapsible(False)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(side)
        self.results_group, self.results = self.results_box()
        split.addWidget(self.results_group)
        split.setSizes([520, 140])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.write_bar("queue.read_only_hint"))
        self.root.addWidget(self.status)
        self.runner = PlanRunner(self, self.results)
        self.reload_btn.setEnabled(False)
        if hasattr(app, "register_opener"):
            app.register_opener(KIND, MODULE_ID, self.load)

    # -- tabs --------------------------------------------------------------------
    def _reverse_tab(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        self.shares_btn = self.button("account.rev.shares", self.find_shares)
        self.shares_btn.setToolTip(t("rev.walk_shares_hint"))
        self.shares_all = QCheckBox(t("rev.all_domains"))
        self.shares_all.setToolTip(t("rev.all_domains_hint"))
        self.shares_stop = self.button("rev.stop", self.stop_shares, busy=False)
        self.shares_stop.setEnabled(False)
        box.addLayout(self.row(self.shares_btn, self.shares_stop))
        box.addWidget(self.shares_all)
        self.reverse = ReverseView(self.app)
        box.addWidget(self.reverse, 1)
        return tab

    def _aliases_tab(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        self.alias_tree = make_tree([t("account.aliases")], multi=True)
        set_tree_menu(
            self.alias_tree,
            lambda: (
                [(t("account.alias_remove"), self.remove_selected_aliases, True)]
                if self.alias_tree.selectedItems()
                else []
            ),
        )
        box.addWidget(self.alias_tree, 1)
        self.alias = QLineEdit()
        self.alias.setPlaceholderText(t("account.alias_hint"))
        self.alias.setAccessibleName(t("account.aliases"))
        self.alias.returnPressed.connect(lambda: self.aliases(add=True))
        box.addLayout(
            self.row(
                self.alias,
                self.button("account.alias_add", lambda: self.aliases(add=True)),
                self.button("account.alias_remove", lambda: self.aliases(add=False)),
                stretch=False,
            )
        )
        return tab

    def _lists_tab(self) -> QWidget:
        tab = QWidget()
        box = QVBoxLayout(tab)
        self.list_tree = make_tree([t("account.list"), t("account.via")], multi=True)
        set_tree_menu(self.list_tree, self._list_menu)
        box.addWidget(self.list_tree, 1)
        self.dl = QLineEdit()
        self.dl.setPlaceholderText(t("account.list_hint"))
        self.dl.setAccessibleName(t("account.list"))
        self.dl.returnPressed.connect(lambda: self.list_member(add=True))
        box.addLayout(
            self.row(
                self.dl,
                self.button("account.list_add", lambda: self.list_member(add=True)),
                self.button("account.list_remove", lambda: self.list_member(add=False)),
                stretch=False,
            )
        )
        return tab

    def _list_menu(self) -> list[MenuEntry]:
        direct = [i for i in self.list_tree.selectedItems() if not i.text(1)]
        if not direct:
            return []
        return [(t("account.list_remove_selected"), self.remove_selected_lists, True)]

    # -- load --------------------------------------------------------------------
    def load(self, name: str | None = None) -> None:
        name = (name or self.name.text()).strip()
        if self.busy or self.profile is None or not name:
            return
        current = self.account.name if self.account is not None else None
        if not self.leave_ok(current, name, self.unsaved()):
            return
        self.name.setText(name)

        def work() -> tuple[Any, ...]:
            try:
                client = self.client()
                account = api.get_account(client, name)
                lists = api.account_membership(client, account.name)
                cos = api.all_cos(client)
            except Exception:
                self.drop_client()
                raise
            try:  # GetGrants may need more rights than the rest of the card
                grants: list[api.SendGrant] | None = api.send_grants(client, account.name)
                error = ""
            except DiamanteError as exc:
                grants, error = None, str(exc)
            try:  # GetShareInfo walks every folder; a failure only empties its tab
                found: list[Share] | None = shares_of(client, account.name)
                share_error = ""
            except DiamanteError as exc:
                found, share_error = None, str(exc)
            try:  # login policy values come from the class of service (applyCos 1)
                login: LoginInfo | None = login_info(client, account.name)
            except DiamanteError:
                login = None
            me = Person(account.name, sorted(account.aliases), {m.name: m.via for m in lists})
            try:  # the other side, without walking the mailboxes (on request)
                other: Result | None = reverse_person(client, me, SEARCHES, walk_shares=False)
                other_error = ""
            except DiamanteError as exc:
                other, other_error = None, str(exc)
            return (
                account,
                lists,
                cos,
                grants,
                error,
                found,
                share_error,
                login,
                other,
                other_error,
            )

        self.start(work, self.loaded, text=t("queue.loading"), failed_key="queue.error")

    def reload(self) -> None:
        if self.account is not None:
            self.load(self.account.name)

    def close_card(self) -> None:
        """Empty the card and the account box (nothing changes on the server)."""
        if self.busy:
            return
        name = self.account.name if self.account is not None else ""
        self.account, self.lists = None, []
        for tree in (self.alias_tree, self.list_tree):
            tree.clear()
        self.general_tab.clear()
        self.features.show_values(None)
        self.features_of = ""
        self.all_attrs.set_rows([])
        self.uquota.show_object("")
        self.state.set_rows([])
        self.state_rows = []
        self.reverse.set_result(None)
        self.card.tabs.setTabText(self.reverse_index, t("account.tab.reverse"))
        self.card.reset()
        self.name.clear()
        self.reload_btn.setEnabled(False)
        if name:
            self.status.set("info", t("qt.card_closed", name=name))

    def loaded(self, result: tuple[Any, ...]) -> None:
        self.account, self.lists, self.cos = result[:3]
        grants, error = (result[3], result[4]) if len(result) > 3 else ([], "")
        found, share_error = (result[5], result[6]) if len(result) > 5 else ([], "")
        a = self.account
        self.browser.select(a.name)
        cos_names = {c.id: c.name for c in self.cos}
        sub = [
            a.get("displayName") or "",
            cos_names.get(a.get("zimbraCOSId") or "", ""),
            a.get("zimbraMailHost") or "",
        ]
        self.card.set_header(a.name, " · ".join(x for x in sub if x), status_badges(a))
        self.general_tab.show_account(a, self.cos)
        self.features_of = ""
        if self.card.tabs.currentIndex() == self.features_index:
            QTimer.singleShot(0, self.load_features)
        self.all_attrs.set_rows(text.all_rows(a))
        self.uquota.show_object(a.id)
        login = result[7] if len(result) > 7 else None
        self.state_rows = status_rows(a, login)
        self.state.set_rows(self.state_rows)
        other = result[8] if len(result) > 8 else None
        self.show_other_side(other, result[9] if len(result) > 9 else "")
        self.alias_tree.clear()
        for alias in a.aliases:
            self.alias_tree.addTopLevelItem(tree_item((alias,), alias))
        self.list_tree.clear()
        for m in self.lists:
            self.list_tree.addTopLevelItem(tree_item((m.name, m.via), m.name))
        fit_columns(self.list_tree)
        self.card.tabs.setTabText(self.lists_index, f"{t('account.tab.lists')} ({len(self.lists)})")
        self.card.tabs.setTabText(self.aliases_index, f"{t('account.aliases')} ({len(a.aliases)})")
        self.ooo.show_account(a)
        self.forwarding.show_account(a)
        self.rights.show_grants(grants, error)
        count = f" ({len(grants)})" if grants is not None else ""
        self.card.tabs.setTabText(self.rights_index, t("account.tab.rights") + count)
        self.access.show_shares(found, share_error)
        count = f" ({len(found)})" if found is not None else ""
        self.card.tabs.setTabText(self.access_index, t("account.tab.access") + count)
        self.reload_btn.setEnabled(True)
        self.status.set("ok", t("account.loaded", name=a.name))
        if hasattr(self.app, "remember"):
            self.app.remember(KIND, a.name)

    # -- the other side (person card) ---------------------------------------------
    def show_other_side(self, other: Result | None, error: str = "") -> None:
        self.reverse.set_result(other)
        if other is None and error:
            self.reverse.note.setText(t("account.rev.unavailable", detail=error))
        count = f" ({len(other.links)})" if other is not None else ""
        self.card.tabs.setTabText(self.reverse_index, t("account.tab.reverse") + count)

    def find_shares(self) -> None:
        """Walk the mailboxes of the domain (or of every domain) for folders shared with
        the person: progress, Stop keeps what was found."""
        other = self.reverse.result
        if self.busy or other is None:
            self.status.set("warning", t("account.press_load"))
            return
        all_domains = self.shares_all.isChecked()
        control = RunControl(progress=lambda d, n, i: self.events.put((d, n, i)))
        self.control = control

        def work() -> Result:
            try:
                return add_shares(self.client(), other, all_domains=all_domains, control=control)
            except Exception:
                self.drop_client()
                raise

        def done(found: Result) -> None:
            self.show_other_side(found)
            if self.reverse.partial:
                self.status.set("warning", t("rev.partial"))
            else:
                shared = len([x for x in found.links if x.kind == "share"])
                self.status.set("ok", t("account.rev.shares_found", count=shared))

        if self.start(work, done, text=t("rev.running"), failed_key="rev.failed"):
            self.shares_stop.setEnabled(True)
            self.timer.start(POLL_MS)

    def stop_shares(self) -> None:
        if self.control is not None:
            self.control.cancel()
            self.shares_stop.setEnabled(False)
            self.status.set("busy", t("rev.stopping"))

    def set_busy(self, busy: bool, text: str = "") -> None:
        super().set_busy(busy, text)
        if not busy:
            self.timer.stop()
            self.shares_stop.setEnabled(False)
            self.control = None

    def poll(self) -> None:
        last = None
        while True:
            try:
                last = self.events.get_nowait()
            except queue.Empty:
                break
        if last is not None and self.busy:
            done, total, item = last
            self.status.set("busy", t("rev.progress", done=done, total=total, item=item))

    def shutdown(self) -> None:
        self.stop_shares()

    def open_mailbox(self) -> None:
        """The Mailbox page opens it (delegated access: write mode and confirmation)."""
        account = self._need_account()
        if account is None:
            return
        if "mailbox" not in getattr(self.app, "openers", {}):
            self.status.set("warning", t("account.mailbox_unavailable"))
            return
        self.app.open_object("mailbox", account.name)

    def load_sessions(self) -> None:
        """Open sessions of this person (``GetSessions`` lists those of the whole server
        that answers: they are read on request and filtered here)."""
        account = self._need_account()
        if account is None or self.busy:
            return
        if getattr(self.app, "is_delegated", lambda: False)():
            self.status.set("info", t("account.sessions.global_only"))
            return
        name = account.name

        def work() -> Sessions:
            try:
                return all_sessions(self.client())
            except Exception:
                self.drop_client()
                raise

        def done(found: Sessions) -> None:
            self.state.set_rows(self.state_rows + session_rows(found, name))
            self.status.set("ok", t("account.sessions.loaded", count=len(found.of(name))))

        self.start(work, done, text=t("logins.loading_sessions"), failed_key="queue.error")

    # -- actions -----------------------------------------------------------------
    def quick_actions(self) -> list[tuple[str, Any]]:
        return [
            (t("account.new"), self.new_account),
            (t("account.quick_open"), self.focus_name),
            (t("account.dup.quick"), lambda: self.app.duplicate_object(KIND)),
        ]

    def focus_name(self) -> None:
        self.browser.filter.setFocus()
        self.browser.filter.selectAll()

    def _need_account(self) -> api.Account | None:
        if self.account is None:
            self.status.set("warning", t("account.press_load"))
        return self.account

    def plan(self, build: Any, *, after: Any = None, after_first: Any = None) -> None:
        account = self._need_account()
        if account is None:
            return
        self.runner.build(
            lambda c: build(c, account), after=after, after_first=after_first, reload=self.load
        )

    def set_status(self, status: str) -> None:
        self.plan(lambda _c, a: plans.plan_status(a, status))

    def lock(self) -> None:
        self.set_status(plans.LOCK_STATUSES[0])

    def unlock(self) -> None:
        # fresh read: failed logins may have been recorded since the card was loaded
        self.plan(lambda c, a: plans.plan_unlock(api.get_account(c, a.name)))

    def reset_password(self) -> None:
        new = plans.generate_password()
        self.plan(
            lambda _c, a: plans.plan_password(a, new, must_change=True),
            after_first=lambda: show_password(self, new),
        )

    def aliases(self, *, add: bool) -> None:
        alias = self.alias.text()
        if add:
            self.plan(lambda _c, a: plans.plan_aliases(a, [alias], []))
        else:
            self.plan(lambda _c, a: plans.plan_aliases(a, [], [alias]))

    def remove_selected_aliases(self) -> None:
        chosen = [str(item_data(i)) for i in self.alias_tree.selectedItems()]
        if chosen:
            self.plan(lambda _c, a: plans.plan_aliases(a, [], chosen))

    def list_member(self, *, add: bool) -> None:
        dl = self.dl.text()
        if add:
            self.plan(lambda c, a: plans.plan_lists(c, a, [dl], []))
        else:
            self.plan(lambda c, a: plans.plan_lists(c, a, [], [dl]))

    def remove_selected_lists(self) -> None:
        chosen = [str(item_data(i)) for i in self.list_tree.selectedItems() if not i.text(1)]
        if chosen:
            self.plan(lambda c, a: plans.plan_lists(c, a, [], chosen))

    def ask_text(self, title: str, label: str, value: str = "") -> str | None:
        """One line typed by the administrator (None when cancelled)."""
        text_value = ask_line(self, title, label, value)
        return text_value.strip() if text_value is not None else None

    def rename(self) -> None:
        account = self._need_account()
        if account is None:
            return
        new = self.ask_text(t("account.rename_title"), t("account.rename_label"), account.name)
        if not new or new.lower() == account.name.lower():
            return
        self.runner.build(
            lambda _c: plans.plan_rename(account, new), reload=None, after=lambda: self.load(new)
        )

    def delete(self) -> None:
        account = self._need_account()
        if account is None:
            return
        typed = self.ask_text(
            t("account.delete_title"), t("account.delete_label", name=account.name)
        )
        if typed is None:
            return
        if typed.lower() != account.name.lower():  # a second, typed confirmation
            self.status.set("warning", t("account.delete_mismatch"))
            return
        self.runner.build(lambda _c: plans.plan_delete(account), reload=None, after=self.forget)

    # -- mailbox maintenance -----------------------------------------------------
    def _ask_server(self, work: Any, words: Any) -> None:
        """A read on the open account: the answer goes to the status line."""
        account = self._need_account()
        if account is None or self.busy:
            return

        def safe() -> Any:
            try:
                return work(self.client(), account.id)
            except Exception:
                self.drop_client()
                raise

        self.start(
            safe,
            lambda found: self.status.set("ok", f"{account.name}: {words(found)}"),
            text=t("qt.working"),
            failed_key="queue.error",
        )

    def mailbox_size(self) -> None:
        self._ask_server(maintenance.mailbox_size, lambda r: maintenance.size_words(r[1]))

    def index_status(self) -> None:
        self._ask_server(
            lambda c, account_id: maintenance.reindex(c, account_id, "status"),
            lambda state: state.words(),
        )

    def maintain(self, build: Any) -> None:
        account = self._need_account()
        if account is not None:
            self.runner.build(lambda _c: build(account), reload=None)

    def forget(self) -> None:
        """The account no longer exists: empty the card."""
        self.account = None
        QTimer.singleShot(0, self.close_card)

    def save_general(self) -> None:
        wanted = self.general_tab.collect()
        names = {c.id: c.name for c in self.cos}
        self.plan(lambda _c, a: plans.plan_modify(a, wanted, names))

    def unsaved(self) -> bool:
        """General data or features changed in the card and not saved."""
        account = self.account
        if account is None:
            return False
        if self.features_of and self.features.changed():
            return True
        try:
            return bool(plans.plan_modify(account, self.general_tab.collect()).steps)
        except ValueError:
            return True

    def _tab_changed(self, index: int) -> None:
        if index == self.features_index:
            self.load_features()

    def load_features(self) -> None:
        """Features and preferences of the account, read when their tab is opened (the
        value in effect and the account's own, two GetAccount)."""
        account = self.account
        if account is None or self.features_of == account.name or self.busy:
            return
        name = account.name

        def work() -> features.Values:
            try:
                return features.read(self.client(), name)
            except Exception:
                self.drop_client()
                raise

        def done(values: features.Values) -> None:
            if self.account is None or self.account.name != name:
                return
            self.features_of = name
            self.features.show_values(values)

        self.start(work, done, text=t("account.features.loading"), failed_key="queue.error")

    def save_features(self) -> None:
        if self.features_of == "":
            self.status.set("info", t("account.features.not_loaded"))
            return
        wanted = self.features.changed()
        own = self.features.own_account
        self.plan(lambda _c, a: plans.plan_modify(own(a), wanted))

    def save_out_of_office(self) -> None:
        wanted = self.ooo.collect()
        self.plan(lambda _c, a: plans.plan_out_of_office(a, wanted))

    def save_forwarding(self) -> None:
        forward_to, keep, hidden = self.forwarding.collect()
        self.plan(lambda _c, a: plans.plan_forwarding(a, forward_to, keep_copy=keep, hidden=hidden))

    def grant_rights(self) -> None:
        grantee, rights = self.rights.grantee.text().strip(), self.rights.chosen_rights()
        if not grantee:
            self.status.set("warning", t("account.rights.need_delegate"))
            return
        self.plan(
            lambda c, a: plans.plan_send_rights(
                a, api.send_grants(c, a.name), grant_to=grantee, rights=rights
            )
        )

    def revoke_selected(self) -> None:
        chosen = self.rights.selected()
        if not chosen:
            self.status.set("warning", t("account.rights.select_first"))
            return
        self.plan(lambda c, a: plans.plan_send_rights(a, api.send_grants(c, a.name), revoke=chosen))

    def grant_access(self) -> None:
        tab = self.access
        grantee = tab.grantee.text().strip()
        if not grantee:
            self.status.set("warning", t("account.access.need_grantee"))
            return
        folder, level = tab.chosen_folder(), str(tab.level.currentData())
        gt = str(tab.grantee_type.currentData())
        self.plan(
            lambda c, a: shares.plan_shares(
                a,
                shares_of(c, a.name),
                folder=folder,
                grantee=grantee,
                grantee_type=gt,
                level=level,
            )
        )

    def revoke_access(self) -> None:
        chosen = self.access.selected()
        if not chosen:
            self.status.set("warning", t("account.rights.select_first"))
            return
        self.plan(lambda c, a: shares.plan_shares(a, shares_of(c, a.name), revoke=chosen))

    def offboard(self) -> None:
        account = self._need_account()
        if account is None:
            return
        dialog = OffboardingDialog(self, account.name)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.options is not None:
            options = dialog.options
            self.plan(lambda c, a: plans.plan_offboarding(c, a, options))

    def duplicate(self, name: str | None = None) -> None:
        """A new account like ``name`` (or the open one): same class of service, same
        settings set on the model, same lists if wanted. Never copied: password,
        aliases, mail. The plan is shown whole and confirmed before anything is sent."""
        source = (name or (self.account.name if self.account is not None else "")).strip()
        profile = self.profile
        if self.busy or profile is None or not source:
            return
        domain = source.partition("@")[2]
        values = ask_duplicate(
            DuplicateDialog(
                self,
                t("account.dup.title"),
                source,
                [
                    ("name", t("account.f.name"), "", f"new.user@{domain or 'example.org'}"),
                    ("givenName", t("account.f.given_name"), "", ""),
                    ("sn", t("account.f.surname"), "", ""),
                    ("displayName", t("account.f.display_name"), "", ""),
                ],
                [("lists", t("account.dup.lists"), True)],
                note=t("account.dup.note"),
                check=lambda v: api.validate_email(v["name"], "account") and None,
            )
        )
        if values is None:
            return
        new = str(values["name"])
        own = {k: str(values[k]) for k in ("givenName", "sn", "displayName") if values[k]}
        with_lists = bool(values["lists"])
        password = plans.generate_password()

        def build(client: Any) -> plans.Plan:
            from diamante.modules.bulk import align, clone

            model = align.read_snapshot(client, profile, "account", source)
            return clone.plan_clone(
                client, model, new, profile, password=password, lists=with_lists, own=own
            )

        self.runner.build(
            build, after_first=lambda: show_password(self, password), reload=self.load
        )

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

        self.runner.build(
            build, after_first=lambda: show_password(self, password), reload=self.load
        )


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


class OffboardingDialog(Dialog):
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


class NewAccountDialog(Dialog):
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


class PasswordDialog(Dialog):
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
