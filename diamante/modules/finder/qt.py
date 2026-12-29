"""Finder page (Qt). Read-only.

One box, four questions: search everywhere, whose is this address, alias conflicts and the
tree of a nested list. Problems (conflicts, cycles) are written in words and coloured.
Right-click a result to open its account card, see who has access to it, or show the
tree of a list.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QTreeWidgetItem

from diamante.core.i18n import t
from diamante.core.soap import SoapClient
from diamante.modules.finder import MODULE_ID, api
from diamante.qt.page import (
    MenuEntry,
    ModulePage,
    add_group,
    fit_columns,
    item_data,
    make_tree,
    mark,
    set_tree_menu,
    tree_item,
)

MODES = ("text", "owner", "conflicts", "tree")
COLUMNS = ("name", "info", "detail")


class FinderPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "find.title")
        self.result: tuple[str, Any] | None = None

        self.mode = QComboBox()
        for m in MODES:
            self.mode.addItem(t(f"find.mode.{m}"), m)
        self.mode.setAccessibleName(t("find.title"))
        self.mode.currentIndexChanged.connect(lambda _i: self.on_mode())
        self.query = QLineEdit()
        self.query.setPlaceholderText(t("find.placeholder"))
        self.query.setAccessibleName(t("find.placeholder"))
        self.query.setMinimumWidth(300)
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self.run)
        self.domain = QLineEdit()
        self.domain.setPlaceholderText("example.org")
        self.domain.setAccessibleName(t("find.domain").rstrip(":"))
        domain_label = QLabel(t("find.domain"))
        domain_label.setBuddy(self.domain)
        self.run_btn = self.primary(self.button("find.run", self.run))
        self.filter = QLineEdit()
        self.filter.setAccessibleName(t("cmp.filter").rstrip(":"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _s: self.render())
        filter_label = QLabel(t("cmp.filter"))
        filter_label.setBuddy(self.filter)
        # the search, then the filter of the results on the right: no row of its own
        top = self.row(self.mode, self.query, domain_label, self.domain, self.run_btn)
        top.addWidget(filter_label)
        top.addWidget(self.filter)
        self.root.addLayout(top)

        self.tree = make_tree(
            [t(f"find.col.{c}") for c in COLUMNS], multi=True, empty=t("empty.finder")
        )
        self.tree.setRootIsDecorated(True)
        self.tree.setAccessibleName(t("find.title"))
        set_tree_menu(self.tree, self._menu)
        self.tree.itemExpanded.connect(lambda _i: self.tree.resizeColumnToContents(0))
        self.root.addWidget(self.tree, 1)
        self.root.addWidget(self.status)
        self.on_mode()
        if hasattr(app, "register_opener"):
            # Lists and domains open here only when their own page (Lists, Domains)
            # is not enabled.
            app.register_opener("dl", MODULE_ID, self.show_tree_of, fallback=True)
            app.register_opener("domain", MODULE_ID, self.search_domain, fallback=True)
            app.register_opener("find", MODULE_ID, self.search_text)

    @property
    def mode_id(self) -> str:
        return str(self.mode.currentData())

    def set_mode(self, mode: str) -> None:
        self.mode.setCurrentIndex(MODES.index(mode))

    def on_mode(self) -> None:
        mode = self.mode_id
        self.query.setEnabled(mode != "conflicts")
        self.domain.setEnabled(mode in ("text", "conflicts"))

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [
            (t("qt.quick.find_owner"), lambda: self._focus_mode("owner")),
            (t("qt.quick.find_conflicts"), lambda: self._focus_mode("conflicts")),
        ]

    def _focus_mode(self, mode: str) -> None:
        self.set_mode(mode)
        (self.run_btn if mode == "conflicts" else self.query).setFocus()

    # -- run ---------------------------------------------------------------------
    def run(self) -> None:
        if self.busy or self.profile is None:
            return
        mode = self.mode_id
        query = self.query.text().strip() if mode != "conflicts" else ""
        domain = self.domain.text().strip() or None
        if mode != "conflicts" and not query:
            self.status.set("warning", t("find.need_query"))
            return
        profile = self.profile
        password = self.guard(self.password)
        if password is None:
            return

        def work() -> tuple[str, Any]:
            with SoapClient(profile, password) as client:
                client.login()
                if mode == "text":
                    return mode, api.search(client, query, domain=domain)
                if mode == "owner":
                    return mode, api.owner_of(client, query)
                if mode == "conflicts":
                    return mode, api.conflicts(client, domain=domain)
                return mode, api.dl_tree(client, query)

        self.start(work, self.show, text=t("find.running"), failed_key="find.failed")

    def show(self, result: tuple[str, Any]) -> None:
        self.result = result
        self.render()

    # -- rendering ---------------------------------------------------------------
    @property
    def needle(self) -> str:
        return self.filter.text().strip().lower()

    @staticmethod
    def entry_values(e: api.DirEntry) -> tuple[str, str, str]:
        if e.kind == "alias":
            return e.name, t("find.points_to", target=e.target or "?"), e.target_type
        info = " ".join(x for x in (e.display, f"<{e.status}>" if e.status else "") if x)
        extra = [a for a in e.addresses if a != e.name.lower()]
        if e.dynamic:
            extra.insert(0, t("find.dynamic"))
        return e.name, info, ", ".join(extra)

    def render(self) -> None:
        self.tree.clear()
        if self.result is None:
            return
        mode, data = self.result
        getattr(self, f"_render_{mode}")(data)
        fit_columns(self.tree)

    def _render_text(self, found: list[api.DirEntry]) -> None:
        shown = 0
        for kind in api.KINDS:
            rows = [(self.entry_values(e), e, None) for e in found if e.kind == kind]
            shown += add_group(self.tree, t(f"find.kind.{kind}"), rows, needle=self.needle)
        text = t("find.count", count=shown)
        if len(found) >= api.MAX_RESULTS:
            self.status.set("warning", text + " — " + t("find.capped", limit=api.MAX_RESULTS))
        else:
            self.status.set("info", text)

    def _render_owner(self, owners: api.Owners) -> None:
        dangling = {a.name for a in owners.dangling}
        problem = "danger" if owners.conflict else None
        add_group(
            self.tree,
            t("find.owners"),
            [(self.entry_values(e), e, problem) for e in owners.owners],
            needle=self.needle,
        )
        add_group(
            self.tree,
            t("find.kind.alias"),
            [
                (self.entry_values(a), a, "danger" if a.name in dangling else None)
                for a in owners.aliases
            ],
            needle=self.needle,
        )
        if owners.conflict:
            self.status.set("danger", t("find.conflict"))
        elif dangling:
            self.status.set("warning", t("find.dangling", alias=", ".join(sorted(dangling))))
        elif not owners.owners:
            self.status.set("info", t("find.nobody", address=owners.address))
        else:
            self.status.set("ok", t("find.owner_ok"))

    def _render_conflicts(self, found: list[api.Conflict]) -> None:
        for kind in ("shared", "dangling"):
            rows = [
                ((c.address, t(f"find.conflict.{kind}"), ", ".join(c.objects)), None, "danger")
                for c in found
                if c.kind == kind
            ]
            add_group(self.tree, t(f"find.conflict.{kind}"), rows, needle=self.needle)
        if found:
            self.status.set("warning", t("find.conflicts_count", count=len(found)))
        else:
            self.status.set("ok", t("find.no_conflicts"))

    def _render_tree(self, tree: api.ListTree) -> None:
        if not self.needle:  # the hierarchy only makes sense unfiltered
            root = self._node_item(tree.root)
            self.tree.addTopLevelItem(root)
            root.setExpanded(True)  # only once in the tree: the first level is open
        rows = [((a, t("find.kind.recipient"), ""), None, None) for a in tree.recipients]
        add_group(self.tree, t("find.recipients"), rows, expanded=False, needle=self.needle)
        cycles = [((c, t("find.node.cycle"), ""), None, "danger") for c in tree.cycles]
        add_group(self.tree, t("find.cycles"), cycles, needle=self.needle)
        text = t("find.tree_summary", people=len(tree.recipients), lists=tree.lists)
        kind = "info"
        if tree.cycles:
            text += " — " + t("find.cycles_found", count=len(tree.cycles))
            kind = "danger"
        if tree.truncated:
            text += " — " + t("find.truncated")
            kind = "warning" if kind == "info" else kind
        self.status.set(kind, text)

    def _node_item(self, node: api.Node) -> QTreeWidgetItem:
        values = (
            node.name,
            t(f"find.node.{node.kind}"),
            t("find.members", count=len(node.children)) if node.children else "",
        )
        problem = "danger" if node.kind in ("cycle", "deep") else None
        item = mark(tree_item(values, node.name), problem)
        for child in node.children:
            item.addChild(self._node_item(child))
        return item

    # -- right-click -------------------------------------------------------------
    def _selected(self) -> tuple[str, str] | None:
        """(kind, address) of the one selected result, if it is an object."""
        items = self.tree.selectedItems()
        if len(items) != 1:
            return None
        data = item_data(items[0])
        if isinstance(data, api.DirEntry):
            if data.kind == "alias":
                return (data.target_type or "account", data.target) if data.target else None
            return data.kind, data.name
        if isinstance(data, str) and "@" in data:
            return "member", data
        return None

    def _menu(self) -> list[MenuEntry]:
        selected = self._selected()
        if selected is None:
            return []
        kind, name = selected
        return self._open_entries(kind, name) + self._object_entries(kind, name)

    def _object_entries(self, kind: str, name: str) -> list[MenuEntry]:
        """Compare and Duplicate, as on the object's own card."""
        from diamante.qt.objects import object_entries

        real = "account" if kind == "member" else kind
        if not hasattr(self.app, "can_compare"):
            return []
        wanted = (t("obj.compare"), t("obj.duplicate"))
        return [e for e in object_entries(self.app, real, name, opened=True) if e[0] in wanted]

    def _open_entries(self, kind: str, name: str) -> list[MenuEntry]:
        openers = getattr(self.app, "openers", {})
        entries: list[MenuEntry] = []
        if kind in ("account", "member") and "account" in openers:
            entries.append(
                (t("qt.open_account"), lambda: self.app.open_object("account", name), False)
            )
        if kind in ("account", "member") and "whohas" in openers:
            entries.append(
                (t("find.who_has_access"), lambda: self.app.open_object("whohas", name), False)
            )
        if kind in ("account", "member") and "reverse" in openers:
            entries.append(
                (t("rev.lookup_this"), lambda: self.app.open_object("reverse", name), False)
            )
        if kind == "dl" and openers.get("dl", (MODULE_ID,))[0] != MODULE_ID:
            entries.append((t("find.open_list"), lambda: self.app.open_object("dl", name), False))
        if kind == "resource" and "resource" in openers:
            entries.append(
                (t("find.open_resource"), lambda: self.app.open_object("resource", name), False)
            )
        if kind in ("dl", "member"):
            entries.append((t("find.show_tree"), lambda: self.show_tree_of(name), False))
        return entries

    def show_tree_of(self, name: str) -> None:
        self.set_mode("tree")
        self.query.setText(name)
        self.run()
        if hasattr(self.app, "remember"):
            self.app.remember("dl", name)

    def search_text(self, text: str) -> None:
        self.set_mode("text")
        self.query.setText(text)
        self.domain.clear()
        self.run()

    def search_domain(self, domain: str) -> None:
        """Everything in a domain: its name as the text, limited to the domain."""
        self.set_mode("text")
        self.query.setText(domain)
        self.domain.setText(domain)
        self.run()
