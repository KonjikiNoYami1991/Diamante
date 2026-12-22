"""History page (Qt): trends of queues, services and mailbox quotas.

Reading the server is read-only; the readings are saved only in the local history file.
Recording happens when asked ("Record now"), automatically while the page is open if the
option is on, or from the CLI (``diamante history record``, e.g. in a scheduled task).
Every chart has the same numbers in the table below it.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QComboBox, QLabel, QRadioButton, QSplitter

from diamante.core.i18n import t
from diamante.modules.history.forecast import Forecast, forecast_account, forecast_all
from diamante.modules.history.recorder import RecordResult, record
from diamante.modules.history.store import HistoryStore
from diamante.modules.history.units import human_bytes, human_count
from diamante.qt.charts import LineChart, Series
from diamante.qt.page import ModulePage, item_data, make_tree, tree_item

VIEWS = ("queue", "services", "quota")
RANGES = (1, 7, 30, 90, 365)
AUTO_MINUTES = (15, 30, 60)
STAT_COLUMNS = ("subject", "last", "max", "avg")
QUOTA_COLUMNS = ("account", "used", "limit", "percent", "per_day", "days_left", "full_on")


class HistoryPage(ModulePage):
    def __init__(self, app: Any) -> None:
        super().__init__(app, "hist.title")
        self.store = HistoryStore(self.profile) if self.profile else None
        self.forecasts: list[Forecast] = []

        self.view_group = QButtonGroup(self)
        view_buttons = []
        for i, view in enumerate(VIEWS):
            radio = QRadioButton(t(f"hist.view.{view}"))
            self.view_group.addButton(radio, i)
            view_buttons.append(radio)
        view_buttons[0].setChecked(True)
        self.view_group.idClicked.connect(lambda _i: self.render())
        self.range = QComboBox()
        for d in RANGES:
            self.range.addItem(t("hist.range", days=d), d)
        self.range.setCurrentIndex(RANGES.index(30))
        self.range.setAccessibleName(t("hist.range", days="").strip())
        self.range.currentIndexChanged.connect(lambda _i: self.render())
        self.record_btn = self.primary(self.button("hist.record", self.record_now))
        self.auto = QCheckBox(t("hist.auto"))
        self.auto.toggled.connect(self.auto_changed)
        self.auto_every = QComboBox()
        for m in AUTO_MINUTES:
            self.auto_every.addItem(str(m), m)
        self.auto_every.setCurrentIndex(1)
        self.auto_every.setAccessibleName(t("hist.minutes"))
        self.auto_every.currentIndexChanged.connect(
            lambda _i: self.auto_changed(False, restart=True)
        )
        show_label = QLabel(t("hist.show"))
        range_label = QLabel(t("hist.period"))
        range_label.setBuddy(self.range)
        self.root.addLayout(
            self.row(show_label, *view_buttons, QLabel(" "), range_label, self.range)
        )
        self.root.addLayout(
            self.row(self.record_btn, self.auto, self.auto_every, QLabel(t("hist.minutes")))
        )

        split = QSplitter(Qt.Orientation.Vertical)
        self.chart = LineChart(value_format=human_count)
        split.addWidget(self.chart)
        self.table = make_tree([t(f"hist.col.{c}") for c in STAT_COLUMNS])
        self.table.setAccessibleName(t("hist.title"))
        self.table.itemSelectionChanged.connect(self.selected)
        split.addWidget(self.table)
        split.setSizes([320, 220])
        self.root.addWidget(split, 1)
        self.root.addWidget(self.status)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.auto_tick)
        self.render()

    # -- helpers -----------------------------------------------------------------
    @property
    def view_id(self) -> str:
        return VIEWS[max(self.view_group.checkedId(), 0)]

    @property
    def days(self) -> int:
        return int(self.range.currentData() or 30)

    def since(self) -> datetime:
        return datetime.now(UTC) - timedelta(days=self.days)

    def columns(self, cols: tuple[str, ...]) -> None:
        self.table.clear()
        self.table.setHeaderLabels([t(f"hist.col.{c}") for c in cols])

    def quick_actions(self) -> list[tuple[str, Any]]:
        return [(t("qt.quick.history"), self.record_now)]

    # -- recording ---------------------------------------------------------------
    def record_now(self) -> None:
        if self.busy or self.profile is None:
            return
        if not self.profile.use_admin:
            self.status.set("warning", t("hist.need_admin"))
            return
        profile, store = self.profile, self.store
        password = self.guard(self.password)
        if password is None:
            return
        self.start(
            lambda: record(profile, password, store=store),
            self.recorded,
            text=t("hist.recording"),
            failed_key="hist.failed",
        )

    def recorded(self, result: RecordResult) -> None:
        text = t("hist.recorded", rows=result.rows, accounts=result.accounts)
        if result.errors:
            self.status.set(
                "warning", text + " — " + t("hist.partial", detail="; ".join(result.errors))
            )
        else:
            self.status.set("ok", text)
        self.render(keep_status=True)

    def auto_changed(self, _checked: bool, *, restart: bool = False) -> None:
        self.timer.stop()
        if not self.auto.isChecked():
            return
        if not restart:
            self.record_now()
        self.timer.start(int(self.auto_every.currentData()) * 60_000)

    def auto_tick(self) -> None:
        if self.auto.isChecked():
            self.record_now()

    # -- rendering ---------------------------------------------------------------
    def render(self, *, keep_status: bool = False) -> None:
        if self.store is None:
            return
        getattr(self, f"render_{self.view_id}")()
        if keep_status or self.busy:
            return
        last = self.store.last_recorded()
        self.status.set(
            "info",
            t("hist.last", when=last.astimezone().strftime("%Y-%m-%d %H:%M"))
            if last
            else t("hist.never"),
        )

    def _stats(self, label: str, values: list[float]) -> None:
        self.table.addTopLevelItem(
            tree_item(
                (
                    label,
                    human_count(values[-1]),
                    human_count(max(values)),
                    human_count(sum(values) / len(values)),
                )
            )
        )

    def render_queue(self) -> None:
        assert self.store is not None
        since = self.since()
        self.columns(STAT_COLUMNS)
        series = []
        for server in (s for s in self.store.subjects("queue") if "/" not in s):
            pts = self.store.series("queue", server, since=since)
            if not pts:
                continue
            series.append(Series(server, [(p.ts, p.value) for p in pts]))
            self._stats(server, [p.value for p in pts])
        self.chart.value_format = human_count
        self.chart.binary = False
        self.chart.set_data(series, empty_text=t("hist.empty"))
        self._fit()

    def render_services(self) -> None:
        assert self.store is not None
        since = self.since()
        self.columns(STAT_COLUMNS)
        series = []
        for label, pts in (
            (t("hist.services_down"), self.store.series("services_down", since=since)),
            (t("hist.services_total"), self.store.series("services_total", since=since)),
        ):
            if not pts:
                continue
            series.append(Series(label, [(p.ts, p.value) for p in pts]))
            self._stats(label, [p.value for p in pts])
        self.chart.value_format = human_count
        self.chart.binary = False
        self.chart.set_data(series, empty_text=t("hist.empty"))
        self._fit()

    def render_quota(self) -> None:
        assert self.store is not None
        self.forecasts = forecast_all(self.store, window_days=max(self.days, 7))
        self.columns(QUOTA_COLUMNS)
        for f in self.forecasts:
            self.table.addTopLevelItem(
                tree_item(
                    (
                        f.account,
                        human_bytes(f.used),
                        human_bytes(f.limit),
                        f"{f.percent:.1f}%",
                        human_bytes(f.per_day) if f.per_day > 0 else t("hist.flat"),
                        f"{f.days_left:.0f}" if f.days_left is not None else "—",
                        f.full_on.astimezone().strftime("%Y-%m-%d") if f.full_on else "—",
                    ),
                    f.account,
                )
            )
        self._fit()
        first = self.table.topLevelItem(0)
        if first is not None:
            self.table.setCurrentItem(first)  # selection draws its chart
        else:
            self.chart_account(None)

    def _fit(self) -> None:
        for c in range(self.table.columnCount()):
            self.table.resizeColumnToContents(c)

    def chart_account(self, account: str | None) -> None:
        assert self.store is not None
        self.chart.value_format = human_bytes
        self.chart.binary = True
        if account is None:
            self.chart.set_data([], empty_text=t("hist.empty_quota"))
            return
        pts = self.store.series("quota_used", account, since=self.since())
        f = forecast_account(self.store, account, window_days=max(self.days, 7))
        limit = (t("hist.quota_limit"), f.limit) if f else None
        self.chart.set_data([Series(account, [(p.ts, p.value) for p in pts])], limit=limit)

    def selected(self) -> None:
        if self.view_id != "quota":
            return
        items = self.table.selectedItems()
        if items:
            self.chart_account(str(item_data(items[0])))
