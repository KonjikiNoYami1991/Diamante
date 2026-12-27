"""Servers and global configuration page (Qt): the global configuration and every
server in a list on the left, the settings of the one chosen on the right (every
setting of the catalogue in its group, one control each). A server's value either is
set on the server or comes from the global configuration; removing it goes back to
the global value. Changes go through the usual plan (confirmation, dry run, audit)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QSplitter, QTabWidget, QVBoxLayout, QWidget

from diamante.core.attrcat import Values
from diamante.core.i18n import t
from diamante.modules.servers import api, plans
from diamante.qt.attrtree import AttrTree, Words
from diamante.qt.page import ModulePage, item_data, make_tree, tree_item

GLOBAL_KEY = ""  # the list row of the global configuration


def words(server: bool) -> Words:
    kind = "server" if server else "global"
    return Words(
        own=t(f"srv.from.{kind}.own"),
        inherited=t("srv.from.server.global"),
        unset=t("srv.from.unset"),
        will_inherit=t(f"srv.from.{kind}.will_remove"),
        inherit_menu=t(f"srv.remove.{kind}"),
        only_own=t(f"srv.only_own.{kind}"),
        note=t("srv.note"),
    )


class ServersPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "srv.title")
        self.servers: list[api.Server] = []
        self.current: api.Server | None = None  # None = global configuration
        self.shown_key: str | None = None
        self.values = Values()

        self.load_btn = self.primary(self.button("srv.load", self.load))
        self.root.addLayout(self.row(self.load_btn))
        self.list = make_tree([t("srv.col.object")], empty=t("srv.press_load"))
        self.list.setAccessibleName(t("srv.list"))
        self.list.itemSelectionChanged.connect(self._picked)
        self.list.itemActivated.connect(lambda item, _c: self.open(item_data(item)))

        right = QWidget()
        box = QVBoxLayout(right)
        box.setContentsMargins(0, 0, 0, 0)
        self.heading = QLabel(t("srv.press_load"))
        font = QFont(self.heading.font())
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.3)
        self.heading.setFont(font)
        box.addWidget(self.heading)
        self.settings = AttrTree(
            api.catalog(),
            self.row(self.primary(self.button("srv.save", self.save))),
            words(False),
            t("srv.settings"),
        )
        self.settings.setVisible(False)  # shown once something is chosen
        box.addWidget(self.settings, 1)
        self.filler = QWidget()  # keeps the heading at the top while nothing is shown
        box.addWidget(self.filler, 1)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.list)
        split.addWidget(right)
        split.setSizes([200, 1040])
        from diamante.modules.servers.qt_volumes import VolumesTab

        self.volumes = VolumesTab(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(split, t("srv.tab.settings"))
        self.tabs.addTab(self.volumes, t("vol.tab"))
        outer = QSplitter(Qt.Orientation.Vertical)
        outer.addWidget(self.tabs)
        self.results_group, self.results = self.results_box()
        outer.addWidget(self.results_group)
        outer.setSizes([620, 120])
        self.root.addWidget(outer, 1)
        self.root.addWidget(self.write_bar("srv.read_only_hint"))
        self.root.addWidget(self.status)
        from diamante.qt.plans import PlanRunner

        self.runner = PlanRunner(self, self.results)

    # -- reading -----------------------------------------------------------------------
    def load(self) -> None:
        """The list: the global configuration and every server (GetAllServers)."""

        def work() -> list[api.Server]:
            try:
                return api.list_servers(self.client())
            except Exception:
                self.drop_client()
                raise

        self.start(work, self.listed, text=t("srv.loading"))

    def listed(self, servers: list[api.Server]) -> None:
        self.servers = servers
        self.list.clear()
        self.list.addTopLevelItem(tree_item((t("srv.global"),), GLOBAL_KEY))
        for server in servers:
            self.list.addTopLevelItem(tree_item((server.name,), server.id))
        self.status.set("ok", t("srv.listed", count=len(servers)))
        self.list.setCurrentItem(self.list.topLevelItem(0))

    def _picked(self) -> None:
        items = self.list.selectedItems()
        if items:
            self.open(item_data(items[0]))

    def open(self, key: Any) -> None:
        """Read the settings of the global configuration (key "") or of a server."""
        key = str(key or "")
        server = next((s for s in self.servers if s.id == key), None)
        if key and server is None:
            return
        if not self.leave_ok(self.shown_key, key, bool(self.settings.changed())):
            self._reselect()
            return

        def work() -> Values:
            try:
                if server is None:
                    return api.read_global(self.client())
                return api.read_server(self.client(), server.id)
            except Exception:
                self.drop_client()
                raise

        def done(values: Values) -> None:
            self.show(server, values)

        self.start(work, done, text=t("srv.reading"))

    def show(self, server: api.Server | None, values: Values) -> None:
        self.current, self.values = server, values
        self.shown_key = server.id if server is not None else GLOBAL_KEY
        self.heading.setText(server.name if server is not None else t("srv.global"))
        self.settings.words = words(server is not None)
        self.settings.only_own.setText(self.settings.words.only_own)
        scope = api.SERVER if server is not None else api.GLOBAL
        self.settings.show_values(values, api.names(scope))
        self.settings.setVisible(True)
        self.filler.setVisible(False)

    def _reselect(self) -> None:
        """Back to the row of what is shown (the move was cancelled)."""
        self.list.blockSignals(True)
        for i in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(i)
            if str(item_data(item) or "") == self.shown_key:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)

    # -- changes -----------------------------------------------------------------------
    def save(self) -> None:
        if self.shown_key is None:
            self.status.set("warning", t("srv.open_first"))
            return
        wanted = self.settings.changed()
        before = dict(self.values.own)
        server = self.current
        key = self.shown_key
        if server is None:
            self.runner.build(
                lambda _c: plans.plan_global(before, wanted),
                reload=None,
                after=lambda: self.open(key),
            )
        else:
            self.runner.build(
                lambda _c: plans.plan_server(server, before, wanted),
                reload=None,
                after=lambda: self.open(key),
            )

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("srv.quick"), self.load)]
