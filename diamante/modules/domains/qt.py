"""Domains and classes of service page (Qt, M17h). Read-only.

Two tabs. **Domains**: every domain with its status, accounts (and account limit) and
default class of service; the domain card shows its settings, accounts by class of
service against the limits, the fullest mailboxes and every attribute. **Classes of
service**: every class of service with how many accounts use it; the card shows its
policies, the accounts per domain and, on request, the accounts themselves (each opens
in its account card). Problems are marked in words, never colour alone. Domains and
classes of service opened from the search box or from recent items open here.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel,
    QLineEdit,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from diamante.core.i18n import t
from diamante.core.redact import redact
from diamante.modules.domains import MODULE_ID, api
from diamante.qt.card import AttributeTable, CardStart, ObjectCard
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    fit_columns,
    item_data,
    make_tree,
    mark,
    set_tree_menu,
    tree_item,
)
from diamante.qt.widgets import muted

KIND_DOMAIN = "domain"
KIND_COS = "cos"
GIB = 1024**3


def _size(value: int) -> str:
    return f"{value / GIB:.2f} GB"


def status_text(status: str) -> str:
    return t(f"dom.status.{status}") if status in api.STATUSES else status


def limit_state(limit: api.Limit, warn: float, crit: float) -> tuple[str, str | None]:
    """Words and mark kind for an account limit."""
    if limit.percent >= crit:
        return t("dom.limit.crit"), "danger"
    if limit.percent >= warn:
        return t("dom.limit.warn"), "warning"
    return t("dom.limit.ok"), None


def setting_rows(domain: api.Domain, view: api.Overview) -> list[tuple[str, str]]:
    """Domain settings in words (class of service ids shown by name)."""
    rows = []
    for attr in api.DOMAIN_SETTINGS:
        values = domain.attrs.get(attr)
        if not values:
            continue
        if attr == "zimbraDomainStatus":
            shown = status_text(values[0])
        elif attr == "zimbraDomainDefaultCOSId":
            shown = view.cos_name(values[0])
        elif attr == "zimbraDomainCOSMaxAccounts":
            shown = ", ".join(f"{view.cos_name(c)}: {n}" for c, n in domain.cos_max.items())
        elif attr == "zimbraDomainAliasTargetId":
            shown = values[0]
        else:
            shown = ", ".join(values)
        rows.append((t(f"dom.set.{attr}"), shown))
    default = view.effective_default(domain)
    if not domain.default_cos_id and default is not None:
        rows.append(
            (t("dom.set.zimbraDomainDefaultCOSId"), t("dom.server_default", name=default.name))
        )
    if domain.alias_of is not None:
        target = domain.alias_of or "?"
        rows.insert(0, (t("dom.alias_of"), target))
    for attr in sorted(a for a in domain.attrs if a in api.DEPRECATED):
        rows.append((attr, f"{', '.join(domain.attrs[attr])} ({t('dom.deprecated')})"))
    return rows


def policy_rows(cos: api.Cos) -> list[tuple[str, str]]:
    rows = [
        (t(f"dom.pol.{a}"), ", ".join(cos.attrs[a])) for a in api.COS_SETTINGS if cos.attrs.get(a)
    ]
    for attr in sorted(a for a in cos.attrs if a in api.DEPRECATED):
        rows.append((attr, f"{', '.join(cos.attrs[attr])} ({t('dom.deprecated')})"))
    return rows


def all_rows(name: str, obj_id: str, attrs: dict[str, list[str]]) -> list[tuple[str, str]]:
    return [("ID", obj_id)] + [(k, ", ".join(v)) for k, v in sorted(attrs.items())]


class DomainsPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "dom.title")
        self.view: api.Overview | None = None
        self.domain: api.Domain | None = None
        self.cos: api.Cos | None = None

        self.load_btn = self.button("dom.load", self.load)
        self.filter = QLineEdit()
        self.filter.setAccessibleName(t("cmp.filter").rstrip(":"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.render())
        filter_label = QLabel(t("cmp.filter"))
        filter_label.setBuddy(self.filter)
        self.root.addLayout(self.row(self.load_btn, filter_label, self.filter))
        note = muted(t("dom.note"))
        note.setWordWrap(True)
        self.root.addWidget(note)
        self.add_scope_note()

        self.tabs = QTabWidget()
        self.tabs.addTab(self._domains_tab(), t("dom.tab.domains"))
        self.tabs.addTab(self._cos_tab(), t("dom.tab.cos"))
        self.root.addWidget(self.tabs, 1)
        self.root.addWidget(self.status)
        if hasattr(app, "register_opener"):
            app.register_opener(KIND_DOMAIN, MODULE_ID, self.open_domain)
            app.register_opener(KIND_COS, MODULE_ID, self.open_cos)

    # -- layout ------------------------------------------------------------------
    def _domains_tab(self) -> QWidget:
        self.domain_tree = make_tree(
            [
                t("dom.col.domain"),
                t("dom.col.status"),
                t("dom.col.accounts"),
                t("dom.col.default_cos"),
            ]
        )
        self.domain_tree.setAccessibleName(t("dom.tab.domains"))
        fit_columns(self.domain_tree)  # the headers are long: none is cut while empty
        self.domain_tree.itemActivated.connect(
            lambda item, _c: self.open_domain(str(item_data(item) or ""))
        )
        set_tree_menu(self.domain_tree, self._domain_menu)
        self.domain_start = CardStart(
            t("dom.press_load"), self.open_domain, app=self.app, kind=KIND_DOMAIN
        )
        card = ObjectCard(t("dom.press_load"), on_close=self.close_domain, start=self.domain_start)
        self.domain_card = card
        self.domain_settings = AttributeTable()
        card.add_tab(self.domain_settings, t("dom.card.settings"))
        self.by_cos = make_tree(
            [t("dom.col.cos"), t("dom.col.accounts"), t("dom.col.limit"), t("dom.col.state")]
        )
        self.by_cos.setAccessibleName(t("dom.card.accounts"))
        self.by_cos.itemActivated.connect(
            lambda item, _c: self.open_cos(str(item_data(item) or ""))
        )
        card.add_tab(self.by_cos, t("dom.card.accounts"))
        quota = QWidget()
        qb = QVBoxLayout(quota)
        self.quota_note = muted(t("dom.quota_note"))
        self.quota_note.setWordWrap(True)
        qb.addWidget(self.quota_note)
        self.quota = make_tree(
            [t("dom.col.account"), t("dom.col.used"), t("dom.col.quota"), t("dom.col.percent")]
        )
        self.quota.setAccessibleName(t("dom.card.quota"))
        self.quota.itemActivated.connect(lambda item, _c: self._open_account(item_data(item)))
        qb.addWidget(self.quota, 1)
        card.add_tab(quota, t("dom.card.quota"))
        self.domain_general = AttributeTable()
        card.add_tab(self.domain_general, t("account.tab.general"))
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.domain_tree)
        split.addWidget(card)
        split.setSizes([600, 420])  # the list wider: its columns are long
        return split

    def _cos_tab(self) -> QWidget:
        self.cos_tree = make_tree(
            [t("dom.col.cos"), t("dom.col.accounts"), t("dom.col.domains"), t("dom.col.default_of")]
        )
        self.cos_tree.setAccessibleName(t("dom.tab.cos"))
        fit_columns(self.cos_tree)
        self.cos_tree.itemActivated.connect(
            lambda item, _c: self.open_cos(str(item_data(item) or ""))
        )
        set_tree_menu(self.cos_tree, self._cos_menu)
        self.cos_start = CardStart(t("dom.press_load"), self.open_cos, app=self.app, kind=KIND_COS)
        card = ObjectCard(t("dom.press_load"), on_close=self.close_cos, start=self.cos_start)
        self.cos_card = card
        self.members_btn = self.button("dom.list_members", self.list_members)
        card.add_action(self.members_btn)
        card.end_actions()
        self.policies = AttributeTable()
        card.add_tab(self.policies, t("dom.card.policies"))
        usage = QWidget()
        ub = QVBoxLayout(usage)
        self.usage = make_tree([t("dom.col.domain"), t("dom.col.accounts"), t("dom.col.how")])
        self.usage.setAccessibleName(t("dom.card.usage"))
        self.usage.itemActivated.connect(
            lambda item, _c: self.open_domain(str(item_data(item) or ""))
        )
        ub.addWidget(self.usage, 1)
        ub.addWidget(muted(t("dom.members_hint")))
        self.members = make_tree(
            [t("dom.col.account"), t("dom.col.status"), t("dom.col.how")], multi=True
        )
        self.members.setAccessibleName(t("dom.members"))
        self.members.itemActivated.connect(lambda item, _c: self._open_account(item_data(item)))
        set_tree_menu(self.members, self._member_menu)
        ub.addWidget(self.members, 2)
        card.add_tab(usage, t("dom.card.usage"))
        self.cos_general = AttributeTable()
        card.add_tab(self.cos_general, t("account.tab.general"))
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.cos_tree)
        split.addWidget(card)
        split.setSizes([600, 420])  # the list wider: its columns are long
        return split

    def close_cos(self) -> None:
        """Empty the class of service card (nothing changes on the server)."""
        if self.busy or self.cos is None:
            return
        name, self.cos = self.cos.name, None
        for tree in (self.usage, self.members):
            tree.clear()
        self.policies.set_rows([])
        self.cos_general.set_rows([])
        self.cos_card.reset()
        self.status.set("info", t("qt.card_closed", name=name))

    # -- menus -------------------------------------------------------------------
    def _domain_menu(self) -> list[MenuEntry]:
        items = self.domain_tree.selectedItems()
        if len(items) != 1 or not item_data(items[0]):
            return []
        name = str(item_data(items[0]))
        return [(t("dom.open_domain"), lambda: self.open_domain(name), False)]

    def _cos_menu(self) -> list[MenuEntry]:
        items = self.cos_tree.selectedItems()
        if len(items) != 1 or not item_data(items[0]):
            return []
        name = str(item_data(items[0]))
        return [(t("dom.open_cos"), lambda: self.open_cos(name), False)]

    def _member_menu(self) -> list[MenuEntry]:
        items = self.members.selectedItems()
        if len(items) != 1 or not item_data(items[0]):
            return []
        name = str(item_data(items[0]))
        return [(t("qt.open_account"), lambda: self._open_account(name), False)]

    def _open_account(self, name: Any) -> None:
        if name and hasattr(self.app, "open_object"):
            self.app.open_object("account", str(name))

    # -- thresholds --------------------------------------------------------------
    def thresholds(self) -> tuple[float, float]:
        if self.profile is None:
            return 85.0, 95.0
        th = self.profile.thresholds
        return float(th.domain_limit_warn_pct), float(th.domain_limit_crit_pct)

    # -- load --------------------------------------------------------------------
    def load(self) -> None:
        if self.busy or self.profile is None:
            return

        def work() -> api.Overview:
            try:
                return api.overview(self.client())
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.loaded, text=t("dom.loading"), failed_key="dom.error")

    def loaded(self, view: api.Overview) -> None:
        self.view = view
        self.render()
        errors = [c.domain for c in view.counts.values() if c.error]
        if errors:
            self.status.set("warning", t("dom.not_counted", names=", ".join(sorted(errors))))
        else:
            self.status.set("ok", t("dom.loaded", domains=len(view.domains), cos=len(view.cos)))

    def render(self) -> None:
        self.domain_tree.clear()
        self.cos_tree.clear()
        view = self.view
        if view is None:
            return
        needle = self.filter.text().strip().lower()
        warn, crit = self.thresholds()
        for d in view.domains:
            row, kind = self._domain_row(d, view, warn, crit)
            if needle and needle not in " ".join(row).lower():
                continue
            self.domain_tree.addTopLevelItem(mark(tree_item(row, d.name), kind))
        fit_columns(self.domain_tree)
        for cos in view.cos:
            usage = view.usage(cos.id)
            default_of = [
                d.name
                for d in view.domains
                if d.alias_of is None and view.effective_default(d) == cos
            ]
            name = cos.name + (f" ({t('dom.server_default_short')})" if cos.default else "")
            row = (name, str(sum(n for _d, n in usage)), str(len(usage)), ", ".join(default_of))
            if needle and needle not in " ".join(row).lower():
                continue
            self.cos_tree.addTopLevelItem(tree_item(row, cos.name))
        fit_columns(self.cos_tree)

    def _domain_row(
        self, d: api.Domain, view: api.Overview, warn: float, crit: float
    ) -> tuple[tuple[str, ...], str | None]:
        counts = view.counts.get(d.name)
        default = view.effective_default(d)
        kind: str | None = None
        status = status_text(d.status) if d.status else t("dom.status.active")
        if d.status and d.status != "active":
            kind = "danger"
        if d.alias_of is not None:
            accounts = t("dom.alias")
        elif counts is None or counts.error:
            accounts, kind = t("dom.not_counted_short"), kind or "warning"
        else:
            accounts = str(counts.total)
            if d.max_accounts:
                accounts = f"{counts.total}/{d.max_accounts}"
            worst = max(view.limits_of_domain(d), key=lambda x: x.percent, default=None)
            if worst is not None:
                words, level = limit_state(worst, warn, crit)
                if level:
                    accounts += f" · {words}"
                    kind = kind or level
        return (d.name, status, accounts, default.name if default else ""), kind

    # -- domain card ---------------------------------------------------------------
    def open_domain(self, name: str) -> None:
        name = name.strip().lower()
        if self.busy or self.profile is None or not name:
            return
        cached = self.view

        def work() -> tuple[api.Domain, api.Overview, list[Any] | str]:
            try:
                client = self.client()
                domain = api.get_domain(client, name)
                cos = cached.cos if cached else api.all_cos(client)
                counts = {domain.name: api.domain_counts(client, domain.name)}
                full: list[Any] | str
                try:
                    full = [] if domain.alias_of is not None else api.fullest(client, domain.name)
                except Exception as exc:  # unified quota: see the module docstring
                    full = str(redact(str(exc)))
                return domain, api.Overview([domain], cos, counts), full
            except ValueError:
                raise
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.domain_loaded, text=t("dom.loading"), failed_key="dom.error")

    def domain_loaded(self, result: tuple[api.Domain, api.Overview, list[Any] | str]) -> None:
        domain, view, full = result
        self.domain = domain
        self.tabs.setCurrentIndex(0)
        warn, crit = self.thresholds()
        counts = view.counts[domain.name]
        badges: list[tuple[str, str]] = []
        if domain.status and domain.status != "active":
            badges.append(("danger", status_text(domain.status)))
        if domain.alias_of is not None:
            badges.append(("info", t("dom.alias")))
        sub = []
        if counts.error:
            sub.append(t("dom.not_counted_short"))
        elif domain.alias_of is None:
            total = str(counts.total) + (f"/{domain.max_accounts}" if domain.max_accounts else "")
            sub.append(t("dom.accounts_n", count=total))
        default = view.effective_default(domain)
        if default is not None:
            sub.append(t("dom.default_cos", name=default.name))
        self.domain_card.set_header(domain.name, " · ".join(sub), badges)
        self.domain_settings.set_rows(setting_rows(domain, view))
        self.domain_general.set_rows(all_rows(domain.name, domain.id, domain.attrs))

        self.by_cos.clear()
        if counts.error:
            item = tree_item((t("dom.not_counted_short"), "", "", counts.error), None)
            self.by_cos.addTopLevelItem(mark(item, "warning"))
        limits = {x.cos_id: x for x in view.limits()}
        if "" in limits:
            x = limits[""]
            words, level = limit_state(x, warn, crit)
            row = (t("dom.all_cos"), str(x.used), str(x.max), f"{words} ({x.percent:.0f}%)")
            self.by_cos.addTopLevelItem(mark(tree_item(row, None), level))
        seen = set()
        for c in counts.counts:
            seen.add(c.cos_id)
            x = limits.get(c.cos_id)
            state, level = ("", None)
            if x is not None:
                words, level = limit_state(x, warn, crit)
                state = f"{words} ({x.percent:.0f}%)"
            row = (c.cos_name, str(c.count), str(x.max) if x else "", state)
            self.by_cos.addTopLevelItem(mark(tree_item(row, c.cos_name), level))
        for cos_id, x in limits.items():
            if cos_id and cos_id not in seen:
                words, level = limit_state(x, warn, crit)
                row = (x.cos_name, "0", str(x.max), f"{words} ({x.percent:.0f}%)")
                self.by_cos.addTopLevelItem(mark(tree_item(row, x.cos_name), level))
        fit_columns(self.by_cos)

        self.quota.clear()
        if isinstance(full, str):
            self.quota_note.setText(t("dom.quota_error", detail=full))
        else:
            self.quota_note.setText(t("dom.quota_note"))
            q_warn = self.profile.thresholds.quota_warn_pct if self.profile else 85.0
            q_crit = self.profile.thresholds.quota_crit_pct if self.profile else 95.0
            for e in full:
                pct, kind = "", None
                if e.limit > 0:
                    pct = f"{e.percent:.0f}%"
                    if e.percent >= q_crit:
                        pct, kind = f"{pct} · {t('dom.limit.crit')}", "danger"
                    elif e.percent >= q_warn:
                        pct, kind = f"{pct} · {t('dom.limit.warn')}", "warning"
                quota = _size(e.limit) if e.limit > 0 else t("dom.unlimited")
                row = (e.name, _size(e.used), quota, pct)
                self.quota.addTopLevelItem(mark(tree_item(row, e.name), kind))
            fit_columns(self.quota)
        self.status.set("ok", t("account.loaded", name=domain.name))
        if hasattr(self.app, "remember"):
            self.app.remember(KIND_DOMAIN, domain.name)

    def close_domain(self) -> None:
        """Empty the domain card (nothing changes on the server)."""
        if self.busy or self.domain is None:
            return
        name, self.domain = self.domain.name, None
        for tree in (self.by_cos, self.quota):
            tree.clear()
        self.domain_settings.set_rows([])
        self.domain_general.set_rows([])
        self.domain_card.reset()
        self.status.set("info", t("qt.card_closed", name=name))

    # -- class of service card --------------------------------------------------------
    def open_cos(self, name: str) -> None:
        name = name.strip()
        if self.busy or self.profile is None or not name:
            return
        cached = self.view

        def work() -> tuple[api.Cos, api.Overview]:
            try:
                client = self.client()
                view = cached or api.overview(client)
                return api.get_cos(client, name), view
            except ValueError:
                raise
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.cos_loaded, text=t("dom.loading"), failed_key="dom.error")

    def cos_loaded(self, result: tuple[api.Cos, api.Overview]) -> None:
        cos, view = result
        if self.view is None:
            self.view = view
            self.render()
        self.cos = cos
        self.tabs.setCurrentIndex(1)
        usage = view.usage(cos.id)
        badges = [("info", t("dom.server_default_short"))] if cos.default else []
        sub = t("dom.cos_usage", accounts=sum(n for _d, n in usage), domains=len(usage))
        self.cos_card.set_header(cos.name, sub, badges)
        self.policies.set_rows(policy_rows(cos))
        self.cos_general.set_rows(all_rows(cos.name, cos.id, cos.attrs))
        self.usage.clear()
        defaults = {
            d.name for d in view.domains if d.alias_of is None and view.effective_default(d) == cos
        }
        for domain, count in usage:
            how = t("dom.via_default_domain") if domain in defaults else ""
            self.usage.addTopLevelItem(tree_item((domain, str(count), how), domain))
        for domain in sorted(defaults - {d for d, _n in usage}):
            self.usage.addTopLevelItem(
                tree_item((domain, "0", t("dom.via_default_domain")), domain)
            )
        errors = sorted(c.domain for c in view.counts.values() if c.error)
        for domain in errors:
            row = (domain, t("dom.not_counted_short"), view.counts[domain].error)
            self.usage.addTopLevelItem(mark(tree_item(row, domain), "warning"))
        fit_columns(self.usage)
        self.members.clear()
        self.status.set("ok", t("account.loaded", name=cos.name))
        if hasattr(self.app, "remember"):
            self.app.remember(KIND_COS, cos.name)

    def list_members(self) -> None:
        cos, view = self.cos, self.view
        if self.busy or self.profile is None or cos is None or view is None:
            return

        def work() -> tuple[list[api.Member], bool]:
            try:
                return api.cos_members(self.client(), cos, view)
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.members_listed, text=t("dom.loading"), failed_key="dom.error")

    def members_listed(self, result: tuple[list[api.Member], bool]) -> None:
        members, truncated = result
        self.members.clear()
        for m in members:
            state = t(f"account.state.{m.status}") if m.status else ""
            how = t("dom.via_default") if m.inherited else t("dom.named")
            kind = "warning" if m.status and m.status != "active" else None
            self.members.addTopLevelItem(mark(tree_item((m.name, state, how), m.name), kind))
        fit_columns(self.members)
        key = "dom.truncated" if truncated else "dom.members_n"
        self.status.set("warning" if truncated else "ok", t(key, count=len(members)))

    # -- quick actions --------------------------------------------------------------
    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.domains"), self.load)]
