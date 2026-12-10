"""Logins and lockouts page (Qt).

One table grouped by problem: accounts locked out by failed logins, failed logins
recorded, passwords expired or expiring, accounts never used or inactive, open
sessions. Every row says its state in words (never colour alone). Right-click an
account to open its card, unlock it or end its web sessions: both are plans shown in
the confirmation dialog (write mode, dry run, audit log).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGroupBox, QLabel, QLineEdit, QSplitter, QVBoxLayout

from diamante.core.i18n import t
from diamante.modules.accounts import api as acc_api
from diamante.modules.accounts import plans as acc_plans
from diamante.modules.logins import MODULE_ID, api, plans
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    add_group,
    fit_columns,
    item_data,
    make_tree,
    set_tree_menu,
)
from diamante.qt.plans import PlanRunner
from diamante.qt.widgets import ReadOnlyText

COLUMNS = ("account", "state", "when", "detail")


def _date(value: datetime | None) -> str:
    return f"{value.astimezone():%Y-%m-%d %H:%M}" if value else ""


class LoginsPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "logins.title")
        self.report: api.LoginReport | None = None
        self.sessions: api.Sessions | None = None

        self.domain = QLineEdit()
        self.domain.setPlaceholderText("example.org")
        self.domain.setAccessibleName(t("logins.domain"))
        self.domain.setClearButtonEnabled(True)
        self.domain.returnPressed.connect(self.load)
        domain_label = QLabel(t("logins.domain"))
        domain_label.setBuddy(self.domain)
        self.load_btn = self.button("logins.load", self.load)
        self.sessions_btn = self.button("logins.load_sessions", self.load_sessions)
        self.root.addLayout(
            self.row(
                domain_label, self.domain, self.load_btn, self.sessions_btn, self.make_dry_run()
            )
        )
        hint = self.read_only_hint("logins.read_only")
        if hint is not None:
            self.root.addWidget(hint)

        self.filter = QLineEdit()
        self.filter.setAccessibleName(t("cmp.filter").rstrip(":"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.render())
        filter_label = QLabel(t("cmp.filter"))
        filter_label.setBuddy(self.filter)
        self.root.addLayout(self.row(filter_label, self.filter))

        self.tree = make_tree([t(f"logins.col.{c}") for c in COLUMNS], multi=False)
        self.tree.setRootIsDecorated(True)
        self.tree.setAccessibleName(t("logins.title"))
        set_tree_menu(self.tree, self._menu)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.tree)
        results_box = QGroupBox(t("qt.results"))
        rb = QVBoxLayout(results_box)
        self.results = ReadOnlyText(wrap=True)
        self.results.setAccessibleName(t("qt.results"))
        rb.addWidget(self.results)
        split.addWidget(results_box)
        split.setSizes([560, 120])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.status)
        self.runner = PlanRunner(self, self.results)
        self.status.set("info", t("logins.hint"))

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.logins"), self.load)]

    # -- loading -----------------------------------------------------------------
    def load(self) -> None:
        if self.busy or self.profile is None:
            return
        domain = self.domain.text().strip() or None

        def work() -> api.LoginReport:
            try:
                return api.collect(self.client(), domain=domain)
            except Exception:
                self.drop_client()
                raise

        def done(report: api.LoginReport) -> None:
            self.report = report
            self.render()

        self.start(work, done, text=t("logins.loading"), failed_key="logins.failed")

    def load_sessions(self) -> None:
        if self.busy or self.profile is None:
            return

        def work() -> api.Sessions:
            try:
                return api.all_sessions(self.client())
            except Exception:
                self.drop_client()
                raise

        def done(found: api.Sessions) -> None:
            self.sessions = found
            self.render()

        self.start(work, done, text=t("logins.loading_sessions"), failed_key="logins.failed")

    # -- table -------------------------------------------------------------------
    def render(self) -> None:
        self.tree.clear()
        needle = self.filter.text().strip().lower()
        profile = self.profile
        if profile is None:
            return
        th = profile.thresholds
        now = datetime.now(UTC)
        shown = 0
        if self.report is not None:
            r = self.report
            locked = []
            for a in r.locked():
                if a.locked_out(now):
                    state = t("logins.state.locked")
                    detail = (
                        t("logins.until", date=_date(a.locked_until))
                        if a.locked_until
                        else t("logins.until_admin")
                    )
                    kind = "danger"
                else:
                    state, detail, kind = t("logins.state.lockout_over"), "", "warning"
                locked.append(((a.name, state, _date(a.locked_at), detail), a.name, kind))
            shown += add_group(self.tree, t("logins.group.locked"), locked, needle=needle)
            failing = [
                (
                    (
                        a.name,
                        t("logins.state.failures"),
                        _date(a.failures[-1]),
                        t("logins.failures", count=len(a.failures), max=a.max_failures or "?"),
                    ),
                    a.name,
                    "warning",
                )
                for a in r.failing()
            ]
            shown += add_group(self.tree, t("logins.group.failing"), failing, needle=needle)
            expired = [
                (
                    (a.name, t("logins.state.expired"), _date(a.password_expires), ""),
                    a.name,
                    "warning",
                )
                for a in r.expired(now)
            ]
            shown += add_group(self.tree, t("logins.group.expired"), expired, needle=needle)
            expiring = [
                (
                    (
                        a.name,
                        t("logins.state.expiring"),
                        _date(a.password_expires),
                        t("logins.days_left", days=(a.password_expires - now).days)
                        if a.password_expires
                        else "",
                    ),
                    a.name,
                    None,
                )
                for a in r.expiring(now, th.expiry_warn_days)
            ]
            shown += add_group(self.tree, t("logins.group.expiring"), expiring, needle=needle)
            never = [
                (
                    (a.name, t("logins.state.never"), _date(a.created), t("logins.created")),
                    a.name,
                    None,
                )
                for a in r.never(now, th.never_used_days)
            ]
            shown += add_group(
                self.tree, t("logins.group.never", days=th.never_used_days), never, needle=needle
            )
            inactive = [
                (
                    (
                        a.name,
                        t("logins.state.inactive"),
                        _date(a.last_logon),
                        t("logins.days_ago", days=(now - a.last_logon).days)
                        if a.last_logon
                        else "",
                    ),
                    a.name,
                    None,
                )
                for a in r.inactive(now, th.inactive_days)
            ]
            shown += add_group(
                self.tree,
                t("logins.group.inactive", days=th.inactive_days),
                inactive,
                needle=needle,
            )
        if self.sessions is not None:
            rows = [
                (
                    (
                        s.account,
                        t(f"logins.session.{s.kind}"),
                        _date(s.accessed),
                        t("logins.session_since", date=_date(s.created)),
                    ),
                    s.account,
                    None,
                )
                for s in self.sessions.sessions
            ]
            shown += add_group(self.tree, t("logins.group.sessions"), rows, needle=needle)
        fit_columns(self.tree)
        if self.sessions is not None and self.sessions.errors:
            self.status.set(
                "warning",
                t("logins.sessions_partial", types=", ".join(sorted(self.sessions.errors))),
            )
        elif self.report is not None or self.sessions is not None:
            self.status.set("ok" if shown == 0 else "info", t("logins.count", count=shown))

    # -- actions -----------------------------------------------------------------
    def selected_account(self) -> str | None:
        items = self.tree.selectedItems()
        if len(items) != 1:
            return None
        value = str(item_data(items[0]) or "")
        return value if "@" in value else None

    def unlock(self, name: str) -> None:
        self.runner.build(
            lambda c: acc_plans.plan_unlock(acc_api.get_account(c, name)), after=self.load
        )

    def end_sessions(self, name: str) -> None:
        listed = self.sessions.of(name) if self.sessions is not None else []
        self.runner.build(lambda _c: plans.plan_end_sessions(name, listed))

    def _menu(self) -> list[MenuEntry]:
        name = self.selected_account()
        if name is None:
            return []
        entries: list[MenuEntry] = []
        if "account" in getattr(self.app, "openers", {}):
            entries.append(
                (t("qt.open_account"), lambda: self.app.open_object("account", name), False)
            )
        entries.append((t("logins.unlock"), lambda: self.unlock(name), True))
        entries.append((t("logins.end_sessions"), lambda: self.end_sessions(name), True))
        return entries


__all__ = ["MODULE_ID", "LoginsPage"]
