"""Domains and classes of service page (Qt, M17h). Settings and policies can be changed
(ModifyDomain / ModifyCos, through the usual plan: confirmation, dry run, audit).

Two tabs. **Domains**: every domain with its status, accounts (and account limit) and
default class of service; the domain card shows its settings, accounts by class of
service against the limits, the fullest mailboxes and every attribute. **Classes of
service**: every class of service with how many accounts use it; the card shows its
policies, the accounts per domain and, on request, the accounts themselves (each opens
in its account card). Problems are marked in words, never colour alone. Domains and
classes of service opened from the search box or from recent items open here.

Both cards have an **All settings** tab: every other setting the official attribute
table lets an administrator give a domain or a class of service, one control each
(``qt/attrtree.py``), with where the value comes from.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from diamante.core import secrets
from diamante.core.attrcat import Values
from diamante.core.errors import DiamanteError
from diamante.core.i18n import t
from diamante.core.redact import redact, shown_attr
from diamante.modules.accounts import quota as unified
from diamante.modules.accounts.qt_quota import UnifiedQuotaTab
from diamante.modules.domains import MODULE_ID, api, plans
from diamante.modules.domains.forms import CosForm, DomainForm
from diamante.modules.domains.qt_directory import DirectoryTab
from diamante.modules.domains.text import (
    free_text,
    policy_rows,
    setting_rows,
    size,
    size_text,
    status_text,
)
from diamante.qt.attrtree import AttrTree, Words
from diamante.qt.card import AttributeTable, CardStart, ObjectCard
from diamante.qt.dialogs import Dialog, ask_line
from diamante.qt.objects import DuplicateDialog, ask_duplicate, object_entries
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    fit_columns,
    item_data,
    keep_in_width,
    make_tree,
    mark,
    set_tree_menu,
    tree_item,
)
from diamante.qt.plans import PlanRunner
from diamante.qt.widgets import StatusLabel, add_row, muted

KIND_DOMAIN = "domain"
KIND_COS = "cos"


def limit_state(limit: api.Limit, warn: float, crit: float) -> tuple[str, str | None]:
    """Words and mark kind for an account limit."""
    if limit.over:
        return t("dom.limit.over"), "danger"
    if limit.percent >= crit:
        return t("dom.limit.crit"), "danger"
    if limit.percent >= warn:
        return t("dom.limit.warn"), "warning"
    return t("dom.limit.ok"), None


def all_rows(name: str, obj_id: str, attrs: dict[str, list[str]]) -> list[tuple[str, str]]:
    return [("ID", obj_id)] + [(k, shown_attr(k, v)) for k, v in sorted(attrs.items())]


def tree_words(kind: str) -> Words:
    """What the "All settings" tree says on a domain or class of service card."""
    return Words(
        own=t(f"dom.all.{kind}.own"),
        inherited=t("dom.all.domain.global"),
        unset=t("srv.from.unset"),
        will_inherit=t(f"dom.all.{kind}.will_remove"),
        inherit_menu=t(f"dom.all.{kind}.remove"),
        only_own=t(f"dom.all.{kind}.only_own"),
        note=t(f"dom.all.{kind}.note"),
    )


class DomainsPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "dom.title")
        self.view: api.Overview | None = None
        self._then: Any = None  # what to do once the lists are read
        self._shown = False
        self.domain: api.Domain | None = None
        self.cos: api.Cos | None = None

        self.load_btn = self.primary(self.button("dom.load", self.load))
        self.filter = QLineEdit()
        self.filter.setAccessibleName(t("cmp.filter").rstrip(":"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.render())
        filter_label = QLabel(t("cmp.filter"))
        filter_label.setBuddy(self.filter)
        self.root.addLayout(
            self.row(
                self.load_btn,
                filter_label,
                self.filter,
                self.button("dom.new_domain", self.new_domain),
                self.button("dom.new_cos", self.new_cos),
            )
        )
        note = muted(t("dom.note"))
        note.setWordWrap(True)
        self.root.addWidget(note)
        self.add_scope_note()

        self.tabs = QTabWidget()
        self.tabs.addTab(self._domains_tab(), t("dom.tab.domains"))
        self.tabs.addTab(self._cos_tab(), t("dom.tab.cos"))
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.tabs)
        self.results_group, self.results = self.results_box()
        split.addWidget(self.results_group)
        split.setSizes([560, 120])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.write_bar("dom.read_only_hint"))
        self.root.addWidget(self.status)
        self.runner = PlanRunner(self, self.results)
        self.servers: dict[str, str] = {}
        if hasattr(app, "register_opener"):
            app.register_opener(KIND_DOMAIN, MODULE_ID, self.open_domain)
            app.register_opener(KIND_COS, MODULE_ID, self.open_cos)

    def showEvent(self, event: Any) -> None:
        """The lists are read by themselves the first time the page is shown (only
        when the password is saved: nothing is asked just for looking)."""
        super().showEvent(event)
        profile = self.profile
        if self._shown or profile is None:
            return
        self._shown = True
        if self.view is None and secrets.has_password(profile.id):
            QTimer.singleShot(0, self.load)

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
        self.domain_tree.setMinimumWidth(250)
        keep_in_width(self.domain_tree)  # beside the card: never a sideways scroll bar
        self.domain_tree.itemActivated.connect(
            lambda item, _c: self.open_domain(str(item_data(item) or ""))
        )
        set_tree_menu(self.domain_tree, self._domain_menu)
        self.domain_start = CardStart(
            t("dom.press_load"), self.open_domain, app=self.app, kind=KIND_DOMAIN
        )
        card = ObjectCard(t("dom.press_load"), on_close=self.close_domain, start=self.domain_start)
        self.domain_card = card
        if hasattr(self.app, "register_duplicator"):
            self.app.register_duplicator(KIND_DOMAIN, MODULE_ID, self.duplicate_domain)
        card.add_object_actions(
            self.app, KIND_DOMAIN, lambda: self.domain.name if self.domain is not None else ""
        )
        card.add_action(self.danger(self.button("dom.delete_domain", self.delete_domain)))
        card.end_actions()
        self.domain_form = DomainForm(
            self.row(self.primary(self.button("dom.form.save_domain", self.save_domain)))
        )
        card.add_tab_group(t("card.group.settings"))
        card.add_tab(self.domain_form, t("dom.card.settings"))
        self.domain_all = AttrTree(
            api.domain_catalog(),
            self.row(self.primary(self.button("dom.all.save", self.save_domain_all))),
            tree_words("domain"),
            t("dom.card.all"),
        )
        card.add_tab(self.domain_all, t("dom.card.all"))
        self.domain_directory = DirectoryTab(self)
        card.add_tab(self.domain_directory, t("dir.tab"))
        self.domain_settings = AttributeTable()
        card.add_tab(self.domain_settings, t("dom.card.summary"))
        self.by_cos = make_tree(
            [
                t("dom.col.cos"),
                t("dom.col.size"),
                t("dom.col.accounts"),
                t("dom.col.seats"),
                t("dom.col.free"),
                t("dom.col.state"),
            ]
        )
        self.by_cos.setAccessibleName(t("dom.card.accounts"))
        self.by_cos.setToolTip(t("dom.seats_tip"))
        self.by_cos.itemActivated.connect(
            lambda item, _c: self.open_cos(str(item_data(item) or ""))
        )
        card.add_tab_group(t("card.group.usage"))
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
        self.domain_uquota = UnifiedQuotaTab(self, card.tabs, unified.domain_rows)
        card.add_tab(self.domain_uquota, t("uquota.tab"))
        self.domain_general = AttributeTable()
        card.add_tab_group(t("account.group.more"))
        card.add_tab(self.domain_general, t("account.tab.general"))
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.domain_tree)
        split.addWidget(card)
        split.setSizes([380, 650])
        split.setChildrenCollapsible(False)
        return split

    def _cos_tab(self) -> QWidget:
        self.cos_tree = make_tree(
            [t("dom.col.cos"), t("dom.col.accounts"), t("dom.col.domains"), t("dom.col.default_of")]
        )
        self.cos_tree.setAccessibleName(t("dom.tab.cos"))
        self.cos_tree.setMinimumWidth(250)
        keep_in_width(self.cos_tree)
        self.cos_tree.itemActivated.connect(
            lambda item, _c: self.open_cos(str(item_data(item) or ""))
        )
        set_tree_menu(self.cos_tree, self._cos_menu)
        self.cos_start = CardStart(t("dom.press_load"), self.open_cos, app=self.app, kind=KIND_COS)
        card = ObjectCard(t("dom.press_load"), on_close=self.close_cos, start=self.cos_start)
        self.cos_card = card
        if hasattr(self.app, "register_duplicator"):
            self.app.register_duplicator(KIND_COS, MODULE_ID, self.duplicate_cos)
        card.add_object_actions(
            self.app, KIND_COS, lambda: self.cos.name if self.cos is not None else ""
        )
        self.members_btn = self.button("dom.list_members", self.list_members)
        card.add_action(self.members_btn)
        card.add_action(self.button("dom.rename_cos", self.rename_cos))
        card.add_action(self.danger(self.button("dom.delete_cos", self.delete_cos)))
        card.end_actions()
        self.cos_form = CosForm(
            self.row(self.primary(self.button("dom.form.save_cos", self.save_cos)))
        )
        card.add_tab_group(t("card.group.settings"))
        card.add_tab(self.cos_form, t("dom.card.policies"))
        self.cos_all = AttrTree(
            api.cos_catalog(),
            self.row(self.primary(self.button("dom.all.save", self.save_cos_all))),
            tree_words("cos"),
            t("dom.card.all"),
        )
        card.add_tab(self.cos_all, t("dom.card.all"))
        self.policies = AttributeTable()
        card.add_tab(self.policies, t("dom.card.summary"))
        usage = QWidget()
        ub = QVBoxLayout(usage)
        self.usage = make_tree(
            [
                t("dom.col.domain"),
                t("dom.col.accounts"),
                t("dom.col.seats"),
                t("dom.col.free"),
                t("dom.col.how"),
            ]
        )
        self.usage.setToolTip(t("dom.seats_tip"))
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
        card.add_tab_group(t("card.group.usage"))
        card.add_tab(usage, t("dom.card.usage"))
        self.cos_uquota = UnifiedQuotaTab(self, card.tabs, unified.cos_rows)
        card.add_tab(self.cos_uquota, t("uquota.tab"))
        self.cos_general = AttributeTable()
        card.add_tab_group(t("account.group.more"))
        card.add_tab(self.cos_general, t("account.tab.general"))
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.cos_tree)
        split.addWidget(card)
        split.setSizes([380, 650])
        split.setChildrenCollapsible(False)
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
        self.cos_uquota.show_object("")
        self.cos_all.show_values(None)
        self.cos_card.reset()
        self.status.set("info", t("qt.card_closed", name=name))

    # -- menus -------------------------------------------------------------------
    def _domain_menu(self) -> list[MenuEntry]:
        items = self.domain_tree.selectedItems()
        if len(items) != 1 or not item_data(items[0]):
            return []
        name = str(item_data(items[0]))
        return object_entries(self.app, KIND_DOMAIN, name) or [
            (t("dom.open_domain"), lambda: self.open_domain(name), False)
        ]

    def _cos_menu(self) -> list[MenuEntry]:
        items = self.cos_tree.selectedItems()
        if len(items) != 1 or not item_data(items[0]):
            return []
        name = str(item_data(items[0]))
        return object_entries(self.app, KIND_COS, name) or [
            (t("dom.open_cos"), lambda: self.open_cos(name), False)
        ]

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
        then, self._then = self._then, None
        if then is not None:  # what was asked before the lists were read
            QTimer.singleShot(0, then)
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
        current = self.domain.name if self.domain is not None else None
        unsaved = bool(self.domain_form.changed()) or (
            self.domain is not None and bool(self.domain_all.changed())
        )
        if not self.leave_ok(current, name, unsaved):
            return
        cached = self.view

        def work() -> tuple[api.Domain, api.Overview, list[Any] | str, Values]:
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
                try:  # the values in effect, for the "All settings" tab
                    values = api.domain_values(client, domain.name, domain)
                except DiamanteError:
                    values = Values(effective=dict(domain.attrs), own=dict(domain.attrs))
                return domain, api.Overview([domain], cos, counts), full, values
            except ValueError:
                raise
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.domain_loaded, text=t("dom.loading"), failed_key="dom.error")

    def domain_loaded(self, result: tuple[Any, ...]) -> None:
        """(domain, overview, fullest mailboxes or why not[, values in effect])."""
        domain, view, full, *more = result
        own = Values(effective=dict(domain.attrs), own=dict(domain.attrs))
        values: Values = more[0] if more else own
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
        self.domain_form.show_domain(domain, view.cos)
        self.domain_all.show_values(values)
        self.domain_directory.show_domain(domain)
        self.domain_general.set_rows(all_rows(domain.name, domain.id, domain.attrs))
        self.domain_uquota.show_object(domain.id)

        self.by_cos.clear()
        if counts.error:
            item = tree_item((t("dom.not_counted_short"), "", "", "", "", counts.error), None)
            self.by_cos.addTopLevelItem(mark(item, "warning"))
        limits = {x.cos_id: x for x in view.limits_of_domain(domain)}

        def seat_row(name: str, size_shown: str, used: int, x: api.Limit | None) -> None:
            if x is None:
                row = (name, size_shown, str(used), t("dom.seats.none"), "", "")
                self.by_cos.addTopLevelItem(tree_item(row, name or None))
                return
            words, level = limit_state(x, warn, crit)
            state = f"{words} ({x.percent:.0f}%)"
            row = (name, size_shown, str(used), str(x.max), free_text(x), state)
            self.by_cos.addTopLevelItem(mark(tree_item(row, x.cos_name or None), level))

        if "" in limits:
            seat_row(t("dom.all_cos"), "", limits[""].used, limits[""])
        seen = set()
        for c in counts.counts:
            seen.add(c.cos_id)
            seat_row(c.cos_name, size_text(view.cos_size(c.cos_id)), c.count, limits.get(c.cos_id))
        for cos_id, x in limits.items():
            if cos_id and cos_id not in seen:
                seat_row(x.cos_name, size_text(x.size), 0, x)
        fit_columns(self.by_cos)

        self.quota.clear()
        if isinstance(full, str):
            self.quota_note.setText(t("dom.quota_error", detail=full))
        else:
            limited = any(e.limit > 0 for e in full)
            self.quota_note.setText(
                t("dom.quota_note" if limited or not full else "dom.quota_largest")
            )
            for column in (2, 3):  # quota and use only mean something with a limit
                self.quota.setColumnHidden(column, bool(full) and not limited)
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
                quota = size(e.limit) if e.limit > 0 else t("dom.unlimited")
                row = (e.name, size(e.used), quota, pct)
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
        self.domain_uquota.show_object("")
        self.domain_all.show_values(None)
        self.domain_directory.show_domain(None)
        self.domain_card.reset()
        self.status.set("info", t("qt.card_closed", name=name))

    # -- class of service card --------------------------------------------------------
    def open_cos(self, name: str) -> None:
        name = name.strip()
        if self.busy or self.profile is None or not name:
            return
        current = self.cos.name if self.cos is not None else None
        unsaved = bool(self.cos_form.changed()) or (
            self.cos is not None and bool(self.cos_all.changed())
        )
        if not self.leave_ok(current, name, unsaved):
            return
        cached = self.view

        def work() -> tuple[api.Cos, api.Overview, dict[str, str]]:
            try:
                client = self.client()
                view = cached or api.overview(client)
                cos = api.get_cos(client, name)
                try:  # every server, for the pool of the form (GetAllServers)
                    servers = api.server_names_by_id(client)
                except DiamanteError:
                    servers = {}
                return cos, view, servers
            except ValueError:
                raise
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.cos_loaded, text=t("dom.loading"), failed_key="dom.error")

    def cos_loaded(self, result: tuple[api.Cos, api.Overview, dict[str, str]]) -> None:
        cos, view, servers = result
        if self.view is None:
            self.view = view
            self.render()
        self.cos = cos
        self.tabs.setCurrentIndex(1)
        usage = view.usage(cos.id)
        badges = [("info", t("dom.server_default_short"))] if cos.default else []
        sub = " · ".join(
            (
                t("dom.cos_size", size=size_text(view.cos_size(cos.id))),
                t("dom.cos_usage", accounts=sum(n for _d, n in usage), domains=len(usage)),
            )
        )
        self.cos_card.set_header(cos.name, sub, badges)
        self.servers = servers
        self.policies.set_rows(policy_rows(cos, servers))
        self.cos_form.show_cos(cos, servers)
        self.cos_all.show_values(Values(effective=dict(cos.attrs), own=dict(cos.attrs)))
        self.cos_general.set_rows(all_rows(cos.name, cos.id, cos.attrs))
        self.cos_uquota.show_object(cos.id)
        self.usage.clear()
        defaults = {
            d.name for d in view.domains if d.alias_of is None and view.effective_default(d) == cos
        }
        seats = {x.domain: x for x in view.limits() if x.cos_id == cos.id}

        def usage_row(domain: str, count: int) -> None:
            how = t("dom.via_default_domain") if domain in defaults else ""
            x = seats.get(domain)
            seats_shown, free, level = t("dom.seats.none"), "", None
            if x is not None:
                words, level = limit_state(x, *self.thresholds())
                seats_shown, free = str(x.max), free_text(x)
                if level and not x.over:
                    free = f"{free} · {words}"  # words too, never colour alone
            row = (domain, str(count), seats_shown, free, how)
            self.usage.addTopLevelItem(mark(tree_item(row, domain), level))

        for domain, count in usage:
            usage_row(domain, count)
        for domain in sorted((defaults | set(seats)) - {d for d, _n in usage}):
            usage_row(domain, 0)
        errors = sorted(c.domain for c in view.counts.values() if c.error)
        for domain in errors:
            row = (domain, t("dom.not_counted_short"), "", "", view.counts[domain].error)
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
    # -- changes -----------------------------------------------------------------
    def save_domain(self) -> None:
        domain, view = self.domain, self.view
        if domain is None:
            self.status.set("warning", t("dom.form.open_first"))
            return
        wanted = self.domain_form.changed()
        cos = view.cos if view is not None else []
        names = {c.id: c.name for c in cos}
        self.runner.build(
            lambda _c: plans.plan_domain(domain, wanted, names),
            reload=None,
            after=lambda: self.open_domain(domain.name),
        )

    def save_cos(self) -> None:
        cos = self.cos
        if cos is None:
            self.status.set("warning", t("dom.form.open_first"))
            return
        wanted, servers = self.cos_form.changed(), dict(self.servers)
        self.runner.build(
            lambda _c: plans.plan_cos(cos, wanted, servers),
            reload=None,
            after=lambda: self.open_cos(cos.name),
        )

    def save_domain_all(self) -> None:
        domain = self.domain
        if domain is None:
            self.status.set("warning", t("dom.form.open_first"))
            return
        wanted = self.domain_all.changed()
        self.runner.build(
            lambda _c: plans.plan_domain_settings(domain, wanted),
            reload=None,
            after=lambda: self.open_domain(domain.name),
        )

    def save_cos_all(self) -> None:
        cos = self.cos
        if cos is None:
            self.status.set("warning", t("dom.form.open_first"))
            return
        wanted = self.cos_all.changed()
        self.runner.build(
            lambda _c: plans.plan_cos_settings(cos, wanted),
            reload=None,
            after=lambda: self.open_cos(cos.name),
        )

    def server_names(self) -> list[str]:
        """The servers read with the last class of service card (may be empty)."""
        return list(self.servers.values())

    # -- create, copy, rename, delete ------------------------------------------------
    def _loaded_view(self) -> api.Overview | None:
        """The loaded lists (names are checked against them), or a hint to load."""
        if self.busy or self.profile is None:
            return None
        if self.view is None:
            self.status.set("warning", t("dom.new.load_first"))
        return self.view

    def _typed(self, label: str, value: str = "") -> str | None:
        typed = ask_line(self, t("dom.cos_name_title"), label, value)
        return typed.strip() if typed is not None and typed.strip() else None

    def _confirm_name(self, name: str) -> bool:
        """A second, typed confirmation before the plan of a deletion."""
        typed = ask_line(self, t("dom.delete_title"), t("dom.delete_label", name=name))
        if typed is None:
            return False
        if typed.strip().lower() != name.lower():
            self.status.set("warning", t("dom.delete_mismatch"))
            return False
        return True

    def _after_change(self, then: Any = None) -> Any:
        """Read the lists again once a plan has run, then ``then``."""

        def run() -> None:
            if then is not None:
                then()
            self.load()

        return run

    def new_domain(self) -> None:
        view = self._loaded_view()
        if view is None:
            return
        dialog = NewDomainDialog(self, view.cos)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.values is None:
            return
        name, attrs = dialog.values
        existing = [d.name for d in view.domains]
        names = {c.id: c.name for c in view.cos}
        self.tabs.setCurrentIndex(0)
        self.runner.build(
            lambda _c: plans.plan_create_domain(name, attrs, existing, names),
            reload=None,
            after=self._after_change(),
        )

    def duplicate_domain(self, name: str = "") -> None:
        """A new domain with the settings of ``name`` (or of the open one). The lists
        are read first when they are not loaded yet: the new name is checked against
        them and classes of service are shown by name."""
        name = name.strip() or (self.domain.name if self.domain is not None else "")
        if self.busy or self.profile is None or not name:
            return
        self.tabs.setCurrentIndex(0)
        if self.view is None:
            self._then = lambda: self.duplicate_domain(name)
            self.load()
            return
        view = self.view
        existing = [d.name for d in view.domains]
        if name.lower() not in {e.lower() for e in existing}:
            self.status.set("warning", t("ddup.unknown", name=name))
            return

        def check(typed: dict[str, Any]) -> str | None:
            new = api.validate_domain_name(str(typed["name"]))  # ValueError: shown
            return t("dnew.err.exists", name=new) if new in {e.lower() for e in existing} else None

        values = ask_duplicate(
            DuplicateDialog(
                self,
                t("ddup.dialog"),
                name,
                [
                    ("name", t("ddup.name"), "", "new.example.org"),
                    ("description", t("dom.set.description") + ":", "", ""),
                ],
                [("directory", t("ddup.directory"), False)],
                note=t("ddup.note"),
                check=check,
            )
        )
        if values is None:
            return
        new, description = str(values["name"]), str(values["description"])
        directory = bool(values["directory"])
        names = {c.id: c.name for c in view.cos}
        self.runner.build(
            lambda c: plans.plan_duplicate_domain(
                api.get_domain(c, name),
                new,
                existing,
                names,
                description=description,
                directory=directory,
            ),
            reload=None,
            after=self._after_change(),
        )

    def delete_domain(self) -> None:
        domain, view = self.domain, self._loaded_view()
        if domain is None or view is None or not self._confirm_name(domain.name):
            return

        def build(client: Any) -> Any:  # counted again now, not from the loaded list
            return plans.plan_delete_domain(domain, api.domain_counts(client, domain.name))

        def gone() -> None:
            self.domain = None
            self.domain_all.show_values(None)
            self.domain_directory.show_domain(None)
            self.domain_card.reset()

        self.runner.build(build, reload=None, after=self._after_change(gone))

    def new_cos(self) -> None:
        view = self._loaded_view()
        if view is None:
            return
        name = self._typed(t("dom.cos_new_label"))
        if name is None:
            return
        existing = [c.name for c in view.cos]
        self.tabs.setCurrentIndex(1)
        self.runner.build(
            lambda _c: plans.plan_create_cos(name, existing),
            reload=None,
            after=self._after_change(),
        )

    def duplicate_cos(self, name: str = "") -> None:
        """Copy the class ``name`` (or the open one). The lists are read first when
        they are not loaded yet: new names are checked against them."""
        name = name.strip() or (self.cos.name if self.cos is not None else "")
        if self.busy or self.profile is None or not name:
            return
        self.tabs.setCurrentIndex(1)
        if self.view is None:
            self._then = lambda: self.duplicate_cos(name)
            self.load()
            return
        cos = next((c for c in self.view.cos if c.name.lower() == name.lower()), None)
        if cos is None:
            self.status.set("warning", t("dom.cos_unknown", name=name))
            return
        self.copy_cos(cos)

    def copy_cos(self, cos: api.Cos | None = None) -> None:
        cos, view = cos or self.cos, self._loaded_view()
        if cos is None or view is None:
            return
        name = self._typed(t("dom.cos_copy_label", name=cos.name), f"{cos.name}-copy")
        if name is None:
            return
        existing = [c.name for c in view.cos]
        self.runner.build(
            lambda _c: plans.plan_copy_cos(cos, name, existing),
            reload=None,
            after=self._after_change(),
        )

    def rename_cos(self) -> None:
        cos, view = self.cos, self._loaded_view()
        if cos is None or view is None:
            return
        name = self._typed(t("dom.cos_rename_label", name=cos.name), cos.name)
        if name is None or name == cos.name:
            return
        existing = [c.name for c in view.cos]

        def renamed() -> None:
            self.cos = None  # the card shows the old name: open it again by the new one
            self.cos_card.reset()

        self.runner.build(
            lambda _c: plans.plan_rename_cos(cos, name, existing),
            reload=None,
            after=self._after_change(renamed),
        )

    def delete_cos(self) -> None:
        cos, view = self.cos, self._loaded_view()
        if cos is None or view is None or not self._confirm_name(cos.name):
            return

        def build(client: Any) -> Any:  # who uses it is counted again now
            return plans.plan_delete_cos(cos, api.overview(client))

        def gone() -> None:
            self.cos = None
            self.cos_all.show_values(None)
            self.cos_card.reset()

        self.runner.build(build, reload=None, after=self._after_change(gone))

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [
            (t("qt.quick.domains"), self.load),
            (t("dom.new_domain"), self.new_domain),
            (t("dom.new_cos"), self.new_cos),
            (t("ddup.quick"), self.pick_and_duplicate_domain),
        ]

    def pick_and_duplicate_domain(self) -> None:
        if hasattr(self.app, "duplicate_object"):
            self.app.duplicate_object(KIND_DOMAIN)


class NewDomainDialog(Dialog):
    """``values`` = (name, attrs), or None if cancelled."""

    def __init__(self, parent: QWidget | None, cos: list[api.Cos]) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("dom.new_domain").rstrip("…"))
        self.values: tuple[str, dict[str, list[str]]] | None = None
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setPlaceholderText("example.org")
        add_row(form, t("dom.new.name"), self.name)
        self.description = QLineEdit()
        add_row(form, t("dom.set.description"), self.description)
        self.default_cos = QComboBox()
        self.default_cos.addItem(t("dom.new.server_default"), "")
        for c in cos:
            self.default_cos.addItem(c.name, c.id)
        add_row(form, t("dom.new.default_cos"), self.default_cos)
        note = muted(t("dom.new.note"))
        note.setWordWrap(True)
        form.addRow(note)
        self.error = StatusLabel()
        form.addRow(self.error)
        from diamante.modules.accounts.qt import _buttons

        buttons = _buttons(self, "account.f.build")
        buttons.accepted.connect(self.collect)
        form.addRow(buttons)
        self.setMinimumWidth(460)

    def collect(self) -> None:
        try:
            name = api.validate_domain_name(self.name.text())
        except ValueError as exc:
            self.error.set("danger", str(exc))
            self.name.setFocus()
            return
        attrs: dict[str, list[str]] = {}
        if self.description.text().strip():
            attrs["description"] = [self.description.text().strip()]
        if self.default_cos.currentData():
            attrs["zimbraDomainDefaultCOSId"] = [str(self.default_cos.currentData())]
        self.values = (name, attrs)
        self.accept()
